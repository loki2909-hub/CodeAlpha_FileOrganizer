"""Bridge connecting the Flask web app to the existing CLI FileOrganizer engine."""

from __future__ import annotations

import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from file_organizer.config import (
    DEFAULT_EXTENSIONS,
    ExecutionSummary,
    OrganizerConfig,
    normalize_extensions,
    parse_date_filter,
    parse_size_bytes,
)
from file_organizer.exceptions import FileOrganizerError
from file_organizer.organizer import FileOrganizer
from web.extensions import db
from web.models import FileRecord, OrganizationJob, utcnow
from web.services.auth_service import log_user_activity
from web.services.upload_service import get_job_workspace


class OrganizationJobError(ValueError):
    """Raised when a web organization job cannot be configured or executed."""


@dataclass(frozen=True)
class JobOptions:
    """User-selected options for previewing or executing an organization job."""

    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS
    recursive: bool = False
    dry_run: bool = False
    verbose: bool = False
    min_size_raw: str = ""
    max_size_raw: str = ""
    after_raw: str = ""
    before_raw: str = ""


def parse_job_options(
    *,
    extensions_raw: str = "",
    recursive: bool = False,
    dry_run: bool = False,
    verbose: bool = False,
    min_size_raw: str = "",
    max_size_raw: str = "",
    after_raw: str = "",
    before_raw: str = "",
) -> JobOptions:
    """Validate web form parameters before passing them to ``OrganizerConfig``."""
    raw_exts = [
        part.strip()
        for part in extensions_raw.replace(";", ",").replace(" ", ",").split(",")
        if part.strip()
    ]
    try:
        exts = normalize_extensions(raw_exts) if raw_exts else DEFAULT_EXTENSIONS
        if min_size_raw.strip():
            parse_size_bytes(min_size_raw.strip())
        if max_size_raw.strip():
            parse_size_bytes(max_size_raw.strip())
        if after_raw.strip():
            parse_date_filter(after_raw.strip(), end_of_day=False)
        if before_raw.strip():
            parse_date_filter(before_raw.strip(), end_of_day=True)
    except FileOrganizerError as exc:
        raise OrganizationJobError(str(exc)) from exc

    return JobOptions(
        extensions=exts,
        recursive=recursive,
        dry_run=dry_run,
        verbose=verbose,
        min_size_raw=min_size_raw.strip(),
        max_size_raw=max_size_raw.strip(),
        after_raw=after_raw.strip(),
        before_raw=before_raw.strip(),
    )


def _build_output_zip(output_dir: Path, zip_path: Path) -> bool:
    """Package organized output files into a safe downloadable ZIP archive."""
    if not output_dir.exists():
        return False
    files = sorted(p for p in output_dir.rglob("*") if p.is_file() and not p.is_symlink())
    if not files:
        return False

    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in files:
            arcname = item.relative_to(output_dir).as_posix()
            zf.write(item, arcname=arcname)
    return True


def _sync_job_reports(job: OrganizationJob, reports_dir: Path, dry_run: bool) -> None:
    prefix = "report_dryrun_" if dry_run else "report_run_"
    for ext, attr in (
        ("txt", "report_txt_name"),
        ("csv", "report_csv_name"),
        ("json", "report_json_name"),
    ):
        matches = sorted(
            reports_dir.glob(f"{prefix}*.{ext}"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if matches:
            setattr(job, attr, matches[0].name)


def run_organization_job(job: OrganizationJob, options: JobOptions) -> ExecutionSummary:
    """Execute the existing ``FileOrganizer`` engine inside the job's isolated workspace."""
    workspace = get_job_workspace(job.user_id, job.job_uuid)
    uploads_dir = workspace / "uploads"
    output_dir = workspace / "output"
    reports_dir = workspace / "reports"
    logs_dir = workspace / "logs"

    if not uploads_dir.exists():
        raise OrganizationJobError("Uploaded files for this job are no longer available.")

    # Reset previous output folder if re-running from a staged preview or re-organizing.
    if not options.dry_run and output_dir.exists():
        shutil.rmtree(output_dir, ignore_errors=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    try:
        min_size = parse_size_bytes(options.min_size_raw) if options.min_size_raw else None
        max_size = parse_size_bytes(options.max_size_raw) if options.max_size_raw else None
        modified_after = (
            parse_date_filter(options.after_raw, end_of_day=False) if options.after_raw else None
        )
        modified_before = (
            parse_date_filter(options.before_raw, end_of_day=True) if options.before_raw else None
        )

        config = OrganizerConfig(
            source=uploads_dir,
            destination=output_dir,
            extensions=options.extensions,
            recursive=options.recursive,
            dry_run=options.dry_run,
            verbose=options.verbose,
            quiet=True,
            min_size=min_size,
            max_size=max_size,
            modified_after=modified_after,
            modified_before=modified_before,
            follow_symlinks=False,
            log_dir=logs_dir,
            report_dir=reports_dir,
            report_formats=("txt", "csv", "json"),
            generate_reports=True,
        )
    except FileOrganizerError as exc:
        raise OrganizationJobError(str(exc)) from exc

    job.mode = "dry-run" if options.dry_run else "execute"
    job.recursive = options.recursive
    job.verbose = options.verbose
    job.extensions = ",".join(options.extensions)
    job.min_size = min_size
    job.max_size = max_size
    job.modified_after = options.after_raw or None
    job.modified_before = options.before_raw or None
    job.status = "running"
    db.session.commit()

    try:
        with FileOrganizer(config) as organizer:
            summary = organizer.run()
    except FileOrganizerError as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = utcnow()
        db.session.commit()
        raise OrganizationJobError(str(exc)) from exc

    # Update job metrics cleanly from real engine results.
    job.files_scanned = summary.total_scanned
    job.files_detected = summary.files_detected
    job.files_moved = summary.would_move_files if options.dry_run else summary.moved_files
    job.files_skipped = summary.skipped_files
    job.files_failed = summary.failed_files
    job.duplicate_conflicts = summary.duplicate_conflicts
    job.total_bytes = summary.total_bytes_planned if options.dry_run else summary.total_bytes_moved
    job.duration = summary.duration_seconds
    job.error_message = "; ".join(summary.errors) if summary.errors else None
    job.completed_at = utcnow()

    if options.dry_run:
        job.status = "preview"
    elif summary.failed_files > 0 and summary.moved_files > 0:
        job.status = "partial"
    elif summary.has_failures and summary.moved_files == 0:
        job.status = "failed"
    else:
        job.status = "completed"

    _sync_job_reports(job, reports_dir, options.dry_run)

    # Package organized files for safe download on real execution.
    if not options.dry_run:
        zip_name = f"organized_{job.job_uuid[:8]}.zip"
        zip_path = workspace / zip_name
        if _build_output_zip(output_dir, zip_path):
            job.output_zip_name = zip_name

    # Replace per-file records with exact engine outcomes while preserving skipped unrelated info.
    FileRecord.query.filter_by(job_id=job.id).delete()
    recorded_sources: set[str] = set()
    for rec in summary.records:
        recorded_sources.add(rec.source_path)
        db.session.add(
            FileRecord(
                job_id=job.id,
                original_name=rec.filename,
                stored_name=rec.source_path,
                destination_name=rec.destination_name,
                file_extension=rec.extension,
                file_size=rec.size_bytes,
                status=rec.status.value,
                renamed_for_duplicate=rec.renamed_for_duplicate,
                error_message=rec.reason or None,
            )
        )

    # Also record remaining files inside uploads_dir that were ignored (unrelated extensions).
    if uploads_dir.exists():
        iterator = uploads_dir.rglob("*") if options.recursive else uploads_dir.iterdir()
        for entry in sorted(iterator):
            if not entry.is_file() or entry.is_symlink():
                continue
            rel = entry.relative_to(uploads_dir).as_posix()
            if rel in recorded_sources:
                continue
            db.session.add(
                FileRecord(
                    job_id=job.id,
                    original_name=entry.name,
                    stored_name=rel,
                    destination_name=None,
                    file_extension=entry.suffix.lower(),
                    file_size=entry.stat().st_size,
                    status="skipped",
                    error_message="Extension not in selected target set",
                )
            )

    db.session.commit()

    action = "job_previewed" if options.dry_run else "job_completed"
    verb = "Previewed" if options.dry_run else "Organized"
    log_user_activity(
        job.user_id,
        action,
        f"{verb} job {job.job_uuid[:8]}: {job.files_moved} matched/moved, "
        f"{job.files_skipped} skipped, {job.files_failed} failed.",
    )
    return summary


def cancel_job(job: OrganizationJob) -> None:
    """Cancel a staged/preview job safely and mark its status cancelled."""
    if job.status in {"completed", "partial", "failed"}:
        raise OrganizationJobError("Finished jobs cannot be cancelled.")
    job.status = "cancelled"
    job.completed_at = utcnow()
    db.session.commit()
    log_user_activity(job.user_id, "job_cancelled", f"Cancelled job {job.job_uuid[:8]}.")
