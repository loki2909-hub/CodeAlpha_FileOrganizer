"""Dedicated Admin Portal blueprint with strict server-side role checks."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import or_

from web.decorators import admin_required
from web.extensions import db
from web.forms import LoginForm, SystemSettingsForm
from web.models import ActivityLog, AdminAuditLog, FileRecord, OrganizationJob, User
from web.services.analytics_service import get_admin_charts, get_admin_overview_stats
from web.services.auth_service import AuthError, authenticate_account, log_admin_audit
from web.services.settings_service import (
    get_runtime_settings,
    parse_extension_list,
    update_settings,
)
from web.services.upload_service import delete_job_workspace

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _safe_admin_redirect(fallback: str) -> str:
    """Only redirect back to same-host admin URLs to prevent open redirects."""
    referrer = request.referrer
    if referrer:
        ref = urlparse(referrer)
        host = urlparse(request.host_url)
        if ref.netloc == host.netloc and ref.path.startswith("/admin"):
            return referrer
    return fallback


@admin_bp.route("/login", methods=["GET", "POST"])
def login() -> Any:
    if (
        current_user.is_authenticated
        and current_user.is_admin
        and session.get("auth_portal") == "admin"
    ):
        return redirect(url_for("admin.dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        try:
            admin = authenticate_account(
                form.identifier.data or "",
                form.password.data or "",
                require_admin=True,
            )
        except AuthError as exc:
            flash(str(exc), "danger")
        else:
            session.clear()
            login_user(admin, remember=False)
            session.permanent = True
            session["auth_portal"] = "admin"
            flash(f"Signed in to Admin Portal as {admin.username}.", "success")
            return redirect(url_for("admin.dashboard"))

    return render_template("admin/login.html", form=form)


@admin_bp.route("/logout", methods=["POST"])
def logout() -> Any:
    if current_user.is_authenticated and current_user.is_admin:
        log_admin_audit(current_user.id, "admin_logout", target_user_id=current_user.id)
    logout_user()
    session.clear()
    flash("Signed out of Admin Portal.", "info")
    return redirect(url_for("admin.login"))


@admin_bp.route("")
@admin_bp.route("/dashboard")
@admin_required
def dashboard() -> object:
    stats = get_admin_overview_stats()
    charts = get_admin_charts(days=14)
    recent_jobs = OrganizationJob.query.order_by(OrganizationJob.created_at.desc()).limit(8).all()
    recent_audits = AdminAuditLog.query.order_by(AdminAuditLog.created_at.desc()).limit(8).all()
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        charts=charts,
        recent_jobs=recent_jobs,
        recent_audits=recent_audits,
    )


@admin_bp.route("/users")
@admin_required
def users() -> object:
    page = max(1, request.args.get("page", 1, type=int))
    search = request.args.get("q", "", type=str).strip()
    role_filter = request.args.get("role", "", type=str).strip().lower()

    query = User.query
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            or_(
                User.full_name.ilike(like_term),
                User.username.ilike(like_term),
                User.email.ilike(like_term),
            )
        )
    if role_filter in {"user", "admin"}:
        query = query.filter(User.role == role_filter)

    users_page = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=10, error_out=False
    )
    return render_template(
        "admin/users.html",
        users_page=users_page,
        search=search,
        role_filter=role_filter,
    )


@admin_bp.route("/users/<int:user_id>")
@admin_required
def user_detail(user_id: int) -> object:
    account = db.session.get(User, user_id)
    if account is None:
        abort(404)
    jobs = (
        OrganizationJob.query.filter_by(user_id=account.id)
        .order_by(OrganizationJob.created_at.desc())
        .limit(20)
        .all()
    )
    activities = (
        ActivityLog.query.filter_by(user_id=account.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(20)
        .all()
    )
    return render_template(
        "admin/user_detail.html",
        account=account,
        jobs=jobs,
        activities=activities,
    )


@admin_bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
@admin_required
def toggle_active(user_id: int) -> object:
    account = db.session.get(User, user_id)
    if account is None:
        abort(404)
    if account.id == current_user.id:
        flash("You cannot deactivate your own admin account.", "warning")
        return redirect(url_for("admin.users"))

    account.is_active = not account.is_active
    db.session.commit()
    action = "user_activated" if account.is_active else "user_deactivated"
    log_admin_audit(
        current_user.id,
        action,
        target_user_id=account.id,
        details=f"Toggled active state for @{account.username} -> {account.is_active}.",
    )
    flash(
        f"Account @{account.username} is now {'active' if account.is_active else 'inactive'}.",
        "success",
    )
    return redirect(_safe_admin_redirect(url_for("admin.users")))


@admin_bp.route("/users/<int:user_id>/toggle-suspend", methods=["POST"])
@admin_required
def toggle_suspend(user_id: int) -> object:
    account = db.session.get(User, user_id)
    if account is None:
        abort(404)
    if account.id == current_user.id:
        flash("You cannot suspend your own admin account.", "warning")
        return redirect(url_for("admin.users"))

    account.is_suspended = not account.is_suspended
    db.session.commit()
    action = "user_suspended" if account.is_suspended else "user_unsuspended"
    log_admin_audit(
        current_user.id,
        action,
        target_user_id=account.id,
        details=f"Toggled suspension for @{account.username} -> {account.is_suspended}.",
    )
    flash(
        f"Account @{account.username} has been "
        f"{'suspended' if account.is_suspended else 'reinstated'}.",
        "success",
    )
    return redirect(_safe_admin_redirect(url_for("admin.users")))


@admin_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id: int) -> object:
    account = db.session.get(User, user_id)
    if account is None:
        abort(404)
    if account.id == current_user.id:
        flash("You cannot delete your own admin account.", "danger")
        return redirect(url_for("admin.users"))
    if account.is_admin:
        flash(
            "Deleting another administrator account via the web UI is blocked for safety.", "danger"
        )
        return redirect(url_for("admin.users"))

    username = account.username
    target_id = account.id
    for job in OrganizationJob.query.filter_by(user_id=account.id).all():
        delete_job_workspace(account.id, job.job_uuid)
    db.session.delete(account)
    db.session.commit()
    log_admin_audit(
        current_user.id,
        "user_deleted",
        target_user_id=target_id,
        details=f"Deleted user account @{username} and all associated workspaces.",
    )
    flash(f"User @{username} has been safely deleted.", "info")
    return redirect(url_for("admin.users"))


@admin_bp.route("/jobs")
@admin_required
def jobs() -> object:
    page = max(1, request.args.get("page", 1, type=int))
    search = request.args.get("q", "", type=str).strip()
    status_filter = request.args.get("status", "", type=str).strip().lower()

    query = OrganizationJob.query.join(User, OrganizationJob.user_id == User.id)
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            or_(
                OrganizationJob.job_uuid.ilike(like_term),
                User.username.ilike(like_term),
                User.email.ilike(like_term),
            )
        )
    if status_filter in {"completed", "preview", "partial", "failed", "cancelled", "staged"}:
        query = query.filter(OrganizationJob.status == status_filter)

    jobs_page = query.order_by(OrganizationJob.created_at.desc()).paginate(
        page=page, per_page=12, error_out=False
    )
    return render_template(
        "admin/jobs.html",
        jobs_page=jobs_page,
        search=search,
        status_filter=status_filter,
    )


@admin_bp.route("/jobs/<job_uuid>")
@admin_required
def job_detail(job_uuid: str) -> object:
    job = OrganizationJob.query.filter_by(job_uuid=job_uuid).first()
    if job is None:
        abort(404)
    records = FileRecord.query.filter_by(job_id=job.id).order_by(FileRecord.id.asc()).all()
    return render_template("admin/job_detail.html", job=job, records=records)


@admin_bp.route("/audit-logs")
@admin_required
def audit_logs() -> object:
    page = max(1, request.args.get("page", 1, type=int))
    search = request.args.get("q", "", type=str).strip()

    query = AdminAuditLog.query
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            or_(
                AdminAuditLog.action.ilike(like_term),
                AdminAuditLog.details.ilike(like_term),
            )
        )
    logs_page = query.order_by(AdminAuditLog.created_at.desc()).paginate(
        page=page, per_page=15, error_out=False
    )
    return render_template("admin/audit_logs.html", logs_page=logs_page, search=search)


@admin_bp.route("/settings", methods=["GET", "POST"])
@admin_required
def settings() -> object:
    current = get_runtime_settings()
    form = SystemSettingsForm(
        max_file_size_mb=current.max_file_size_mb,
        max_job_size_mb=current.max_job_size_mb,
        max_files_per_job=current.max_files_per_job,
        allowed_extensions=",".join(sorted(current.allowed_extensions)),
        zip_max_entries=current.zip_max_entries,
        zip_max_uncompressed_mb=current.zip_max_uncompressed_mb,
        zip_max_ratio=current.zip_max_ratio,
        retention_hours=current.retention_hours,
    )

    if form.validate_on_submit():
        parsed_exts = parse_extension_list(form.allowed_extensions.data or "")
        if not parsed_exts:
            flash("Please provide at least one valid allowed file extension.", "danger")
            return render_template("admin/settings.html", form=form)

        updates = {
            "max_file_size_mb": str(form.max_file_size_mb.data),
            "max_job_size_mb": str(form.max_job_size_mb.data),
            "max_files_per_job": str(form.max_files_per_job.data),
            "allowed_extensions": ",".join(sorted(parsed_exts)),
            "zip_max_entries": str(form.zip_max_entries.data),
            "zip_max_uncompressed_mb": str(form.zip_max_uncompressed_mb.data),
            "zip_max_ratio": str(form.zip_max_ratio.data),
            "retention_hours": str(form.retention_hours.data),
        }
        update_settings(updates, admin_id=current_user.id)
        log_admin_audit(
            current_user.id,
            "settings_updated",
            details=(
                f"Updated limits: file={updates['max_file_size_mb']}MB, "
                f"job={updates['max_job_size_mb']}MB, "
                f"max_files={updates['max_files_per_job']}, "
                f"retention={updates['retention_hours']}h."
            ),
        )
        flash("System settings saved successfully.", "success")
        return redirect(url_for("admin.settings"))

    return render_template("admin/settings.html", form=form)
