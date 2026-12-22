"""Real SQLAlchemy analytics aggregations for user and admin dashboards."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func

from web.extensions import db
from web.models import OrganizationJob, User, utcnow


def get_user_dashboard_stats(user_id: int) -> dict[str, int | float]:
    """Compute real-time KPI statistics scoped strictly to ``user_id``."""
    base = OrganizationJob.query.filter_by(user_id=user_id)
    totals = (
        db.session.query(
            func.coalesce(func.sum(OrganizationJob.files_uploaded), 0),
            func.coalesce(func.sum(OrganizationJob.files_moved), 0),
            func.coalesce(func.sum(OrganizationJob.files_detected), 0),
            func.coalesce(func.sum(OrganizationJob.files_failed), 0),
            func.coalesce(func.sum(OrganizationJob.total_bytes), 0),
        )
        .filter(OrganizationJob.user_id == user_id)
        .one()
    )
    successful_jobs = base.filter(OrganizationJob.status == "completed").count()
    total_jobs = base.count()
    return {
        "total_jobs": total_jobs,
        "total_uploaded": int(totals[0]),
        "total_organized": int(totals[1]),
        "total_detected": int(totals[2]),
        "successful_jobs": successful_jobs,
        "failed_operations": int(totals[3]),
        "total_bytes": int(totals[4]),
    }


def get_user_activity_chart(user_id: int, days: int = 14) -> dict[str, object]:
    """Build daily chart series for a user's recent organization jobs."""
    today = utcnow().date()
    start_date = today - timedelta(days=days - 1)
    labels = [(start_date + timedelta(days=i)).strftime("%b %d") for i in range(days)]
    date_keys = [(start_date + timedelta(days=i)).isoformat() for i in range(days)]

    moved_map = {k: 0 for k in date_keys}
    skipped_map = {k: 0 for k in date_keys}
    failed_map = {k: 0 for k in date_keys}

    jobs = OrganizationJob.query.filter(
        OrganizationJob.user_id == user_id,
        OrganizationJob.created_at >= start_date,
    ).all()
    for job in jobs:
        key = job.created_at.date().isoformat()
        if key in moved_map:
            moved_map[key] += job.files_moved
            skipped_map[key] += job.files_skipped
            failed_map[key] += job.files_failed

    return {
        "labels": labels,
        "moved": [moved_map[k] for k in date_keys],
        "skipped": [skipped_map[k] for k in date_keys],
        "failed": [failed_map[k] for k in date_keys],
    }


def get_admin_overview_stats() -> dict[str, int]:
    """Compute global KPI metrics across all users and jobs for the admin dashboard."""
    total_users = User.query.count()
    active_users = User.query.filter_by(is_active=True, is_suspended=False).count()
    total_jobs = OrganizationJob.query.count()
    successful_jobs = OrganizationJob.query.filter_by(status="completed").count()
    failed_jobs = OrganizationJob.query.filter(
        OrganizationJob.status.in_(["failed", "partial"])
    ).count()

    totals = db.session.query(
        func.coalesce(func.sum(OrganizationJob.files_moved), 0),
        func.coalesce(func.sum(OrganizationJob.total_bytes), 0),
    ).one()

    return {
        "total_users": total_users,
        "active_users": active_users,
        "total_jobs": total_jobs,
        "successful_jobs": successful_jobs,
        "failed_jobs": failed_jobs,
        "total_files_processed": int(totals[0]),
        "total_bytes_processed": int(totals[1]),
    }


def get_admin_charts(days: int = 14) -> dict[str, object]:
    """Build multi-chart analytics datasets for the admin portal."""
    today = utcnow().date()
    start_date = today - timedelta(days=days - 1)
    labels = [(start_date + timedelta(days=i)).strftime("%b %d") for i in range(days)]
    date_keys = [(start_date + timedelta(days=i)).isoformat() for i in range(days)]

    reg_map = {k: 0 for k in date_keys}
    jobs_map = {k: 0 for k in date_keys}
    files_map = {k: 0 for k in date_keys}

    for user in User.query.filter(User.created_at >= start_date).all():
        key = user.created_at.date().isoformat()
        if key in reg_map:
            reg_map[key] += 1

    for job in OrganizationJob.query.filter(OrganizationJob.created_at >= start_date).all():
        key = job.created_at.date().isoformat()
        if key in jobs_map:
            jobs_map[key] += 1
            files_map[key] += job.files_moved

    status_counts = {
        "Completed": OrganizationJob.query.filter_by(status="completed").count(),
        "Preview": OrganizationJob.query.filter_by(status="preview").count(),
        "Partial": OrganizationJob.query.filter_by(status="partial").count(),
        "Failed": OrganizationJob.query.filter_by(status="failed").count(),
        "Cancelled": OrganizationJob.query.filter_by(status="cancelled").count(),
    }

    return {
        "labels": labels,
        "registrations": [reg_map[k] for k in date_keys],
        "daily_jobs": [jobs_map[k] for k in date_keys],
        "daily_files": [files_map[k] for k in date_keys],
        "status_labels": list(status_counts.keys()),
        "status_values": list(status_counts.values()),
    }
