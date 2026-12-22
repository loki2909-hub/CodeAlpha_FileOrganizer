"""User profile, account settings, password change, and history blueprint."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from web.decorators import user_required
from web.extensions import db
from web.forms import ChangePasswordForm, ProfileUpdateForm
from web.models import ActivityLog, OrganizationJob, User
from web.services.auth_service import log_user_activity
from web.services.upload_service import delete_job_workspace

profile_bp = Blueprint("profile", __name__, url_prefix="/profile")


@profile_bp.route("", methods=["GET"])
@user_required
def index() -> object:
    profile_form = ProfileUpdateForm(
        full_name=current_user.full_name,
        email=current_user.email,
    )
    password_form = ChangePasswordForm()

    page = max(1, request.args.get("page", 1, type=int))
    search = request.args.get("q", "", type=str).strip()
    query = OrganizationJob.query.filter_by(user_id=current_user.id)
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            (OrganizationJob.job_uuid.ilike(like_term))
            | (OrganizationJob.status.ilike(like_term))
            | (OrganizationJob.extensions.ilike(like_term))
        )
    history_page = query.order_by(OrganizationJob.created_at.desc()).paginate(
        page=page, per_page=10, error_out=False
    )
    activities = (
        ActivityLog.query.filter_by(user_id=current_user.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(12)
        .all()
    )
    return render_template(
        "user/profile.html",
        profile_form=profile_form,
        password_form=password_form,
        history_page=history_page,
        activities=activities,
        search=search,
    )


@profile_bp.route("/update", methods=["POST"])
@user_required
def update_profile() -> object:
    form = ProfileUpdateForm()
    if not form.validate_on_submit():
        flash("Please provide a valid full name and email address.", "danger")
        return redirect(url_for("profile.index"))

    new_email = (form.email.data or "").strip().lower()
    existing = User.query.filter(
        db.func.lower(User.email) == new_email,
        User.id != current_user.id,
    ).first()
    if existing is not None:
        flash("That email address is already in use by another account.", "danger")
        return redirect(url_for("profile.index"))

    current_user.full_name = (form.full_name.data or "").strip()
    current_user.email = new_email
    db.session.commit()
    log_user_activity(current_user.id, "profile_updated", "Updated profile information.")
    flash("Profile updated successfully.", "success")
    return redirect(url_for("profile.index"))


@profile_bp.route("/change-password", methods=["POST"])
@user_required
def change_password() -> object:
    form = ChangePasswordForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for msg in errors:
                flash(str(msg), "danger")
        return redirect(url_for("profile.index"))

    if not current_user.check_password(form.current_password.data or ""):
        flash("Current password is incorrect.", "danger")
        return redirect(url_for("profile.index"))

    current_user.set_password(form.new_password.data or "")
    db.session.commit()
    log_user_activity(current_user.id, "password_changed", "Changed account password.")
    flash("Your password has been changed successfully.", "success")
    return redirect(url_for("profile.index"))


@profile_bp.route("/clear-history", methods=["POST"])
@user_required
def clear_history() -> object:
    jobs = OrganizationJob.query.filter_by(user_id=current_user.id).all()
    removed = len(jobs)
    for job in jobs:
        delete_job_workspace(current_user.id, job.job_uuid)
        db.session.delete(job)
    db.session.commit()
    log_user_activity(current_user.id, "history_cleared", f"Cleared {removed} organization job(s).")
    flash(f"Cleared {removed} job(s) from your history.", "info")
    return redirect(url_for("profile.index"))
