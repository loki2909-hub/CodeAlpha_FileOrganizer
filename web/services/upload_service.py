"""Safe isolated workspace upload, filename sanitization, and ZIP extraction."""

from __future__ import annotations

import os
import re
import shutil
import stat
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path, PurePosixPath

from flask import current_app
from werkzeug.datastructures import FileStorage

from web.extensions import db
from web.models import FileRecord, OrganizationJob, utcnow
from web.services.settings_service import RuntimeSettings


class UploadSecurityError(ValueError):
    """Raised when an uploaded file or archive violates security/limit policies."""


@dataclass(frozen=True)
class SavedUpload:
    """Summary of an individual file safely stored inside a job workspace."""

    original_name: str
    stored_rel_path: str
    extension: str
    size_bytes: int


_UNSAFE_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def get_job_workspace(user_id: int, job_uuid: str) -> Path:
    """Return the strictly isolated filesystem directory for a user's job."""
    if not re.fullmatch(r"[0-9a-f-]{36}", job_uuid):
        raise UploadSecurityError("Invalid job identifier.")
    root = Path(current_app.config["WORKSPACE_ROOT"]).resolve()
    workspace = (root / str(user_id) / job_uuid).resolve()
    if not _is_within_directory(workspace, root):
        raise UploadSecurityError("Unsafe workspace path detected.")
    return workspace


def _is_within_directory(candidate: Path, base: Path) -> bool:
    cand_norm = os.path.normcase(str(candidate.resolve(strict=False)))
    base_norm = os.path.normcase(str(base.resolve(strict=False)))
    if cand_norm == base_norm:
        return True
    prefix = base_norm if base_norm.endswith(os.sep) else f"{base_norm}{os.sep}"
    return cand_norm.startswith(prefix)


def sanitize_filename(raw_name: str) -> str:
    """Sanitize an uploaded filename while preserving readable Unicode and spaces."""
    normalized = unicodedata.normalize("NFC", raw_name or "")
    # Reject path components explicitly rather than trusting client headers.
    base = normalized.replace("\\", "/").split("/")[-1]
    base = _UNSAFE_CHARS_RE.sub("_", base).strip().strip(".")
    if not base or base in {".", ".."}:
        raise UploadSecurityError(f"Invalid filename: {raw_name!r}")
    if len(base) > 180:
        stem = Path(base).stem[:140]
        suffix = Path(base).suffix[:20]
        base = f"{stem}{suffix}"
    return base


def _sanitize_archive_relpath(raw_member: str) -> PurePosixPath:
    """Validate and sanitize a relative POSIX path inside a ZIP archive."""
    if not raw_member or "\x00" in raw_member:
        raise UploadSecurityError("Archive contains an invalid entry name.")
    unified = raw_member.replace("\\", "/")
    if unified.startswith("/") or re.match(r"^[A-Za-z]:", unified):
        raise UploadSecurityError(f"Archive contains an unsafe absolute path: {raw_member!r}")

    parts: list[str] = []
    for part in PurePosixPath(unified).parts:
        if part in {"", "."}:
            continue
        if part == "..":
            raise UploadSecurityError(f"Archive contains path traversal entry: {raw_member!r}")
        cleaned = _UNSAFE_CHARS_RE.sub("_", part).strip()
        if not cleaned or cleaned in {".", ".."}:
            raise UploadSecurityError(f"Archive contains invalid segment: {raw_member!r}")
        parts.append(cleaned)

    if not parts:
        raise UploadSecurityError("Archive contains an empty path entry.")
    return PurePosixPath(*parts)


def _unique_target_path(base_dir: Path, relative_name: str) -> Path:
    target = (base_dir / relative_name).resolve()
    if not _is_within_directory(target, base_dir):
        raise UploadSecurityError("Resolved upload path escapes job workspace.")

    if not target.exists():
        return target

    stem = target.stem
    suffix = target.suffix
    counter = 1
    while True:
        candidate = target.parent / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return mode == stat.S_IFLNK


def _extract_zip_safely(
    archive_path: Path,
    uploads_dir: Path,
    settings: RuntimeSettings,
    *,
    existing_count: int,
    existing_bytes: int,
) -> list[SavedUpload]:
    """Extract safe files from a ZIP archive with bomb/traversal/symlink defenses."""
    extracted: list[SavedUpload] = []
    total_uncompressed = existing_bytes
    entry_count = 0

    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > settings.zip_max_entries:
                raise UploadSecurityError(
                    f"ZIP archive exceeds maximum allowed entry count ({settings.zip_max_entries})."
                )

            for info in infos:
                if info.is_dir():
                    continue
                if info.flag_bits & 0x1:
                    raise UploadSecurityError("Encrypted ZIP archives are not allowed.")
                if _is_zip_symlink(info):
                    raise UploadSecurityError("ZIP archives containing symlinks are not allowed.")

                rel_posix = _sanitize_archive_relpath(info.filename)
                # Skip macOS metadata clutter safely
                if "__MACOSX" in rel_posix.parts:
                    continue

                ext = Path(rel_posix.name).suffix.lower()
                if ext == ".zip":
                    raise UploadSecurityError("Nested ZIP archives are not allowed.")
                if ext not in settings.allowed_extensions:
                    raise UploadSecurityError(
                        f"Archive member {rel_posix.name!r} has disallowed extension "
                        f"{ext or '<none>'}."
                    )

                entry_count += 1
                if existing_count + entry_count > settings.max_files_per_job:
                    raise UploadSecurityError(
                        f"Upload exceeds maximum of {settings.max_files_per_job} files per job."
                    )

                if info.file_size > settings.max_file_size_bytes:
                    raise UploadSecurityError(
                        f"Archive member {rel_posix.name!r} exceeds per-file limit "
                        f"({settings.max_file_size_mb} MB)."
                    )

                # Defend against ZIP bombs (compression ratio check)
                if info.file_size > 10 * 1024:
                    compressed = max(1, info.compress_size)
                    if (info.file_size / compressed) > settings.zip_max_ratio:
                        raise UploadSecurityError(
                            f"ZIP archive rejected: suspicious compression ratio in "
                            f"{rel_posix.name!r}."
                        )

                total_uncompressed += info.file_size
                if total_uncompressed > settings.zip_max_uncompressed_bytes:
                    raise UploadSecurityError(
                        f"ZIP archive exceeds maximum uncompressed size "
                        f"({settings.zip_max_uncompressed_mb} MB)."
                    )

                target = _unique_target_path(uploads_dir, str(rel_posix))
                target.parent.mkdir(parents=True, exist_ok=True)
                written = 0
                with zf.open(info, "r") as src_stream, target.open("wb") as dst_stream:
                    while True:
                        chunk = src_stream.read(65536)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > settings.max_file_size_bytes or written > (
                            info.file_size + 1024
                        ):
                            target.unlink(missing_ok=True)
                            raise UploadSecurityError(
                                f"Archive member {rel_posix.name!r} exceeded declared size limit."
                            )
                        dst_stream.write(chunk)

                stored_rel = target.relative_to(uploads_dir).as_posix()
                extracted.append(
                    SavedUpload(
                        original_name=rel_posix.name,
                        stored_rel_path=stored_rel,
                        extension=ext,
                        size_bytes=written,
                    )
                )
    except zipfile.BadZipFile as exc:
        raise UploadSecurityError("Uploaded ZIP archive is corrupted or invalid.") from exc

    return extracted


def create_staged_job(
    user_id: int,
    files: list[FileStorage],
    settings: RuntimeSettings,
    *,
    allow_zip: bool = True,
) -> tuple[OrganizationJob, list[SavedUpload]]:
    """Validate and save uploaded files into a brand-new isolated job workspace."""
    valid_files = [f for f in files if f and f.filename and f.filename.strip()]
    if not valid_files:
        raise UploadSecurityError("Please select at least one file to upload.")

    job_uuid = str(uuid.uuid4())
    workspace = get_job_workspace(user_id, job_uuid)
    uploads_dir = workspace / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    saved: list[SavedUpload] = []
    total_bytes = 0
    try:
        for storage in valid_files:
            clean_name = sanitize_filename(storage.filename or "")
            ext = Path(clean_name).suffix.lower()
            if ext not in settings.allowed_extensions:
                raise UploadSecurityError(
                    f"File type {ext or '<no extension>'} is not allowed ({clean_name})."
                )
            if ext == ".zip" and not allow_zip:
                raise UploadSecurityError("ZIP archive uploads are disabled for this job.")

            temp_name = f".incoming_{uuid.uuid4().hex}{ext}" if ext == ".zip" else clean_name
            target = _unique_target_path(uploads_dir, temp_name)

            written = 0
            with target.open("wb") as handle:
                while True:
                    chunk = storage.stream.read(65536)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > settings.max_file_size_bytes:
                        raise UploadSecurityError(
                            f"File {clean_name!r} exceeds maximum size of "
                            f"{settings.max_file_size_mb} MB."
                        )
                    if (total_bytes + written) > settings.max_job_size_bytes:
                        raise UploadSecurityError(
                            f"Total upload exceeds maximum job limit of "
                            f"{settings.max_job_size_mb} MB."
                        )
                    handle.write(chunk)

            if ext == ".zip":
                try:
                    extracted = _extract_zip_safely(
                        target,
                        uploads_dir,
                        settings,
                        existing_count=len(saved),
                        existing_bytes=total_bytes,
                    )
                finally:
                    target.unlink(missing_ok=True)
                saved.extend(extracted)
                total_bytes += sum(item.size_bytes for item in extracted)
            else:
                if len(saved) + 1 > settings.max_files_per_job:
                    target.unlink(missing_ok=True)
                    raise UploadSecurityError(
                        f"Upload exceeds maximum of {settings.max_files_per_job} files per job."
                    )
                stored_rel = target.relative_to(uploads_dir).as_posix()
                saved.append(
                    SavedUpload(
                        original_name=clean_name,
                        stored_rel_path=stored_rel,
                        extension=ext,
                        size_bytes=written,
                    )
                )
                total_bytes += written

        if not saved:
            raise UploadSecurityError("No valid files were found in the uploaded payload.")
    except Exception:
        shutil.rmtree(workspace, ignore_errors=True)
        raise

    job = OrganizationJob(
        user_id=user_id,
        job_uuid=job_uuid,
        status="staged",
        mode="execute",
        files_uploaded=len(saved),
        total_bytes=total_bytes,
    )
    db.session.add(job)
    db.session.flush()

    for item in saved:
        db.session.add(
            FileRecord(
                job_id=job.id,
                original_name=item.original_name,
                stored_name=item.stored_rel_path,
                file_extension=item.extension,
                file_size=item.size_bytes,
                status="uploaded",
            )
        )
    db.session.commit()
    return job, saved


def delete_job_workspace(user_id: int, job_uuid: str) -> None:
    """Safely remove a job's isolated directory tree if it exists."""
    try:
        workspace = get_job_workspace(user_id, job_uuid)
    except UploadSecurityError:
        return
    if workspace.exists():
        shutil.rmtree(workspace, ignore_errors=True)


def cleanup_expired_workspaces(retention_hours: int) -> int:
    """Delete temporary workspace directories for jobs older than ``retention_hours``."""
    cutoff = utcnow() - timedelta(hours=max(1, retention_hours))
    expired_jobs: list[OrganizationJob] = OrganizationJob.query.filter(
        OrganizationJob.created_at < cutoff
    ).all()
    cleaned = 0
    for job in expired_jobs:
        workspace = get_job_workspace(job.user_id, job.job_uuid)
        if workspace.exists():
            shutil.rmtree(workspace, ignore_errors=True)
            cleaned += 1
            job.output_zip_name = None
            job.report_txt_name = None
            job.report_csv_name = None
            job.report_json_name = None
    if cleaned:
        db.session.commit()
    return cleaned
