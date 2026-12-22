"""Secure download path resolution for job reports and ZIP archives."""

from __future__ import annotations

from pathlib import Path

from web.models import OrganizationJob
from web.services.upload_service import _is_within_directory, get_job_workspace

REPORT_ATTR_MAP: dict[str, tuple[str, str]] = {
    "txt": ("report_txt_name", "text/plain; charset=utf-8"),
    "csv": ("report_csv_name", "text/csv; charset=utf-8"),
    "json": ("report_json_name", "application/json; charset=utf-8"),
}


def resolve_report_path(job: OrganizationJob, fmt: str) -> tuple[Path, str, str] | None:
    """Return ``(absolute_path, download_name, mimetype)`` for an authorized job report."""
    entry = REPORT_ATTR_MAP.get(fmt.lower())
    if entry is None:
        return None
    attr, mimetype = entry
    filename = getattr(job, attr, None)
    if not filename:
        return None

    workspace = get_job_workspace(job.user_id, job.job_uuid)
    reports_dir = (workspace / "reports").resolve()
    target = (reports_dir / Path(filename).name).resolve()
    if not _is_within_directory(target, reports_dir) or not target.is_file():
        return None

    download_name = f"organizer_report_{job.job_uuid[:8]}.{fmt.lower()}"
    return target, download_name, mimetype


def resolve_output_zip_path(job: OrganizationJob) -> tuple[Path, str] | None:
    """Return ``(absolute_path, download_name)`` for an organized output ZIP."""
    if not job.output_zip_name:
        return None

    workspace = get_job_workspace(job.user_id, job.job_uuid)
    target = (workspace / Path(job.output_zip_name).name).resolve()
    if not _is_within_directory(target, workspace) or not target.is_file():
        return None

    return target, f"organized_files_{job.job_uuid[:8]}.zip"
