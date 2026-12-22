"""User dashboard blueprint with live stats, Chart.js history, and jobs table."""

from __future__ import annotations

from flask import Blueprint, render_template, request
from flask_login import current_user
from sqlalchemy import or_

from web.decorators import user_required
from web.models import ActivityLog, OrganizationJob
from web.services.analytics_service import get_user_activity_chart, get_user_dashboard_stats

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/dashboard")
@user_required
def index() -> object:
    page = max(1, request.args.get("page", 1, type=int))
    search = request.args.get("q", "", type=str).strip()
    status_filter = request.args.get("status", "", type=str).strip().lower()

    stats = get_user_dashboard_stats(current_user.id)
    chart_data = get_user_activity_chart(current_user.id, days=14)

    query = OrganizationJob.query.filter_by(user_id=current_user.id)
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            or_(
                OrganizationJob.job_uuid.ilike(like_term),
                OrganizationJob.extensions.ilike(like_term),
                OrganizationJob.status.ilike(like_term),
            )
        )
    if status_filter in {"completed", "preview", "partial", "failed", "cancelled", "staged"}:
        query = query.filter(OrganizationJob.status == status_filter)

    jobs_page = query.order_by(OrganizationJob.created_at.desc()).paginate(
        page=page, per_page=8, error_out=False
    )
    recent_activities = (
        ActivityLog.query.filter_by(user_id=current_user.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(6)
        .all()
    )

    return render_template(
        "user/dashboard.html",
        stats=stats,
        chart_data=chart_data,
        jobs_page=jobs_page,
        recent_activities=recent_activities,
        search=search,
        status_filter=status_filter,
    )
