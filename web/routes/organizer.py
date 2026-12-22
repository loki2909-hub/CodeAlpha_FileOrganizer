"""Web File Organizer blueprint reusing the existing CLI FileOrganizer engine."""

from __future__ import annotations

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user

from web.decorators import user_required
from web.extensions import db
from web.models import FileRecord, OrganizationJob
from web.services.auth_service import log_user_activity
from web.services.organization_service import (
    OrganizationJobError,
    cancel_job,
    parse_job_options,
    run_organization_job,
)
from web.services.report_service import resolve_output_zip_path, resolve_report_path
from web.services.settings_service import get_runtime_settings
from web.services.upload_service import (
    UploadSecurityError,
    create_staged_job,
    delete_job_workspace,
)

organizer_bp = Blueprint("organizer", __name__, url_prefix="/organizer")


def _get_owned_job_or_404(job_uuid: str) -> OrganizationJob:
    """Strictly enforce per-user ownership on every job route."""
    job: OrganizationJob | None = OrganizationJob.query.filter_by(job_uuid=job_uuid).first()
    if job is None:
        abort(404)
    if job.user_id != current_user.id:
        abort(403)
    return job


@organizer_bp.route("", methods=["GET"])
@user_required
def index() -> object:
    settings = get_runtime_settings()
    active_uuid = request.args.get("job", "", type=str).strip()
    active_job: OrganizationJob | None = None
    active_records: list[FileRecord] = []

    if active_uuid:
        candidate = OrganizationJob.query.filter_by(job_uuid=active_uuid).first()
        if candidate is None:
            abort(404)
        if candidate.user_id != current_user.id:
            abort(403)
        active_job = candidate
        active_records = (
            FileRecord.query.filter_by(job_id=candidate.id).order_by(FileRecord.id.asc()).all()
        )

    return render_template(
        "user/organizer.html",
        settings=settings,
        active_job=active_job,
        active_records=active_records,
    )


@organizer_bp.route("/upload", methods=["POST"])
@user_required
def upload() -> object:
    settings = get_runtime_settings()
    files = request.files.getlist("files")
    try:
        job, saved = create_staged_job(
            current_user.id,
            files,
            settings,
            allow_zip=True,
        )
    except UploadSecurityError as exc:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": False, "error": str(exc)}), 400
        flash(str(exc), "danger")
        return redirect(url_for("organizer.index"))

    log_user_activity(
        current_user.id,
        "files_uploaded",
        f"Uploaded {len(saved)} file(s) into workspace {job.job_uuid[:8]}.",
    )

    payload = {
        "ok": True,
        "job_uuid": job.job_uuid,
        "files_count": len(saved),
        "total_bytes": job.total_bytes,
        "redirect_url": url_for("organizer.index", job=job.job_uuid),
        "files": [
            {
                "name": item.original_name,
                "stored": item.stored_rel_path,
                "ext": item.extension,
                "size": item.size_bytes,
            }
            for item in saved
        ],
    }
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify(payload), 201

    flash(
        f"Uploaded {len(saved)} file(s) safely. Choose your settings to preview or organize.",
        "success",
    )
    return redirect(url_for("organizer.index", job=job.job_uuid))


@organizer_bp.route("/jobs/<job_uuid>/run", methods=["POST"])
@user_required
def run_job(job_uuid: str) -> object:
    job = _get_owned_job_or_404(job_uuid)
    if job.status in {"completed", "partial", "cancelled"}:
        flash(
            "This job has already finished or been cancelled. "
            "Upload a new batch to organize again.",
            "warning",
        )
        return redirect(url_for("organizer.job_detail", job_uuid=job.job_uuid))

    action = request.form.get("action", "execute").strip().lower()
    dry_run = action == "preview" or request.form.get("dry_run") == "on"

    try:
        options = parse_job_options(
            extensions_raw=request.form.get("extensions", ""),
            recursive=request.form.get("recursive") == "on",
            dry_run=dry_run,
            verbose=request.form.get("verbose") == "on",
            min_size_raw=request.form.get("min_size", ""),
            max_size_raw=request.form.get("max_size", ""),
            after_raw=request.form.get("after", ""),
            before_raw=request.form.get("before", ""),
        )
        summary = run_organization_job(job, options)
    except OrganizationJobError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("organizer.index", job=job.job_uuid))

    if dry_run:
        flash(
            f"Dry-run preview complete: {summary.would_move_files} file(s) would be organized "
            f"({summary.duplicate_conflicts} duplicate rename(s), "
            f"{summary.skipped_files} skipped).",
            "info",
        )
        return redirect(url_for("organizer.index", job=job.job_uuid))

    flash(
        f"Organization complete: {summary.moved_files} file(s) organized, "
        f"{summary.skipped_files} skipped, {summary.failed_files} failed.",
        "success" if summary.failed_files == 0 else "warning",
    )
    return redirect(url_for("organizer.job_detail", job_uuid=job.job_uuid))


@organizer_bp.route("/jobs/<job_uuid>/cancel", methods=["POST"])
@user_required
def cancel(job_uuid: str) -> object:
    job = _get_owned_job_or_404(job_uuid)
    try:
        cancel_job(job)
        delete_job_workspace(current_user.id, job.job_uuid)
    except OrganizationJobError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("organizer.job_detail", job_uuid=job.job_uuid))

    flash(f"Job {job.job_uuid[:8]} was cancelled and staged files removed.", "info")
    return redirect(url_for("organizer.index"))


@organizer_bp.route("/jobs/<job_uuid>", methods=["GET"])
@user_required
def job_detail(job_uuid: str) -> object:
    job = _get_owned_job_or_404(job_uuid)
    search = request.args.get("q", "", type=str).strip()
    status_filter = request.args.get("status", "", type=str).strip().lower()

    query = FileRecord.query.filter_by(job_id=job.id)
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            (FileRecord.original_name.ilike(like_term))
            | (FileRecord.destination_name.ilike(like_term))
            | (FileRecord.file_extension.ilike(like_term))
        )
    if status_filter in {"moved", "would_move", "skipped", "failed", "uploaded"}:
        query = query.filter(FileRecord.status == status_filter)

    records = query.order_by(FileRecord.id.asc()).all()
    return render_template(
        "user/job_detail.html",
        job=job,
        records=records,
        search=search,
        status_filter=status_filter,
    )


@organizer_bp.route("/jobs/<job_uuid>/download/zip", methods=["GET"])
@user_required
def download_zip(job_uuid: str) -> object:
    job = _get_owned_job_or_404(job_uuid)
    resolved = resolve_output_zip_path(job)
    if resolved is None:
        flash("No organized ZIP archive is available for this job.", "warning")
        return redirect(url_for("organizer.job_detail", job_uuid=job.job_uuid))

    zip_path, download_name = resolved
    log_user_activity(
        current_user.id, "zip_downloaded", f"Downloaded organized ZIP for {job.job_uuid[:8]}."
    )
    return send_file(
        zip_path,
        as_attachment=True,
        download_name=download_name,
        mimetype="application/zip",
    )


@organizer_bp.route("/jobs/<job_uuid>/download/report/<fmt>", methods=["GET"])
@user_required
def download_report(job_uuid: str, fmt: str) -> object:
    job = _get_owned_job_or_404(job_uuid)
    if fmt.lower() not in {"txt", "csv", "json"}:
        abort(404)
    resolved = resolve_report_path(job, fmt)
    if resolved is None:
        flash(f"The {fmt.upper()} report is not available for this job.", "warning")
        return redirect(url_for("organizer.job_detail", job_uuid=job.job_uuid))

    report_path, download_name, mimetype = resolved
    log_user_activity(
        current_user.id,
        "report_downloaded",
        f"Downloaded {fmt.upper()} report for job {job.job_uuid[:8]}.",
    )
    return send_file(
        report_path,
        as_attachment=True,
        download_name=download_name,
        mimetype=mimetype,
    )


@organizer_bp.route("/jobs/<job_uuid>/delete", methods=["POST"])
@user_required
def delete_job(job_uuid: str) -> object:
    job = _get_owned_job_or_404(job_uuid)
    short_id = job.job_uuid[:8]
    delete_job_workspace(current_user.id, job.job_uuid)
    db.session.delete(job)
    db.session.commit()
    log_user_activity(current_user.id, "job_deleted", f"Deleted organization job {short_id}.")
    flash(f"Job {short_id} and its workspace files were deleted.", "info")
    return redirect(url_for("dashboard.index"))
