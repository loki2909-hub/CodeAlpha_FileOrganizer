"""Public landing page blueprint."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, redirect, render_template, session, url_for
from flask_login import current_user

from web.models import OrganizationJob, User

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index() -> Any:
    """Render the Smart File Organizer Pro landing page."""
    if current_user.is_authenticated:
        if current_user.is_admin and session.get("auth_portal") == "admin":
            return redirect(url_for("admin.dashboard"))
        if not current_user.is_admin:
            return redirect(url_for("dashboard.index"))

    # Public non-sensitive aggregate counters only.
    total_jobs = OrganizationJob.query.filter_by(status="completed").count()
    total_users = User.query.filter_by(role="user").count()
    return render_template(
        "landing.html",
        total_jobs=total_jobs,
        total_users=total_users,
    )
