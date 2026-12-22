"""Dynamic system settings service backed by SQLite."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from flask import current_app

from web.extensions import db
from web.models import SystemSetting

SETTING_DEFINITIONS: Final[dict[str, tuple[str, str]]] = {
    "max_file_size_mb": (
        "DEFAULT_MAX_FILE_SIZE_MB",
        "Maximum size of a single uploaded file (MB).",
    ),
    "max_job_size_mb": ("DEFAULT_MAX_JOB_SIZE_MB", "Maximum combined upload size per job (MB)."),
    "max_files_per_job": (
        "DEFAULT_MAX_FILES_PER_JOB",
        "Maximum files allowed per organization job.",
    ),
    "allowed_extensions": (
        "DEFAULT_ALLOWED_EXTENSIONS",
        "Comma-separated upload extensions allowed by the web app.",
    ),
    "zip_max_entries": ("DEFAULT_ZIP_MAX_ENTRIES", "Maximum files extracted from a ZIP archive."),
    "zip_max_uncompressed_mb": (
        "DEFAULT_ZIP_MAX_UNCOMPRESSED_MB",
        "Maximum total uncompressed size allowed for a ZIP archive (MB).",
    ),
    "zip_max_ratio": (
        "DEFAULT_ZIP_MAX_RATIO",
        "Maximum compression ratio allowed for ZIP members.",
    ),
    "retention_hours": ("DEFAULT_RETENTION_HOURS", "Hours to retain temporary job workspaces."),
}


@dataclass(frozen=True)
class RuntimeSettings:
    """Snapshot of active runtime upload and retention settings."""

    max_file_size_mb: int
    max_job_size_mb: int
    max_files_per_job: int
    allowed_extensions: frozenset[str]
    zip_max_entries: int
    zip_max_uncompressed_mb: int
    zip_max_ratio: int
    retention_hours: int

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def max_job_size_bytes(self) -> int:
        return self.max_job_size_mb * 1024 * 1024

    @property
    def zip_max_uncompressed_bytes(self) -> int:
        return self.zip_max_uncompressed_mb * 1024 * 1024

    @property
    def allowed_extensions_str(self) -> str:
        return ", ".join(sorted(self.allowed_extensions))


def ensure_default_settings() -> None:
    """Seed missing default settings rows into ``system_settings``."""
    changed = False
    for key, (config_attr, description) in SETTING_DEFINITIONS.items():
        if SystemSetting.query.filter_by(key=key).first() is None:
            default_value = str(current_app.config[config_attr])
            db.session.add(SystemSetting(key=key, value=default_value, description=description))
            changed = True
    if changed:
        db.session.commit()


def _parse_int_setting(raw: str, fallback: int, *, minimum: int = 1) -> int:
    try:
        parsed = int(raw.strip())
        return parsed if parsed >= minimum else fallback
    except ValueError:
        return fallback


def parse_extension_list(raw: str) -> frozenset[str]:
    """Parse comma- or space-separated extensions into normalized lowercase values."""
    parts = [p.strip().lower() for p in raw.replace(";", ",").replace(" ", ",").split(",")]
    result: set[str] = set()
    for part in parts:
        if not part:
            continue
        ext = part if part.startswith(".") else f".{part}"
        if "/" in ext or "\\" in ext or len(ext) < 2 or len(ext) > 16:
            continue
        result.add(ext)
    return frozenset(result)


def get_runtime_settings() -> RuntimeSettings:
    """Load active settings from DB with safe fallback to app config defaults."""
    rows = {row.key: row.value for row in SystemSetting.query.all()}

    def _val(key: str) -> str:
        config_attr, _ = SETTING_DEFINITIONS[key]
        return str(rows.get(key, current_app.config[config_attr]))

    allowed_exts = parse_extension_list(_val("allowed_extensions"))
    if not allowed_exts:
        allowed_exts = parse_extension_list(str(current_app.config["DEFAULT_ALLOWED_EXTENSIONS"]))

    return RuntimeSettings(
        max_file_size_mb=_parse_int_setting(
            _val("max_file_size_mb"), int(current_app.config["DEFAULT_MAX_FILE_SIZE_MB"])
        ),
        max_job_size_mb=_parse_int_setting(
            _val("max_job_size_mb"), int(current_app.config["DEFAULT_MAX_JOB_SIZE_MB"])
        ),
        max_files_per_job=_parse_int_setting(
            _val("max_files_per_job"), int(current_app.config["DEFAULT_MAX_FILES_PER_JOB"])
        ),
        allowed_extensions=allowed_exts,
        zip_max_entries=_parse_int_setting(
            _val("zip_max_entries"), int(current_app.config["DEFAULT_ZIP_MAX_ENTRIES"])
        ),
        zip_max_uncompressed_mb=_parse_int_setting(
            _val("zip_max_uncompressed_mb"),
            int(current_app.config["DEFAULT_ZIP_MAX_UNCOMPRESSED_MB"]),
        ),
        zip_max_ratio=_parse_int_setting(
            _val("zip_max_ratio"), int(current_app.config["DEFAULT_ZIP_MAX_RATIO"])
        ),
        retention_hours=_parse_int_setting(
            _val("retention_hours"), int(current_app.config["DEFAULT_RETENTION_HOURS"])
        ),
    )


def update_settings(updates: dict[str, str], *, admin_id: int) -> None:
    """Persist validated admin changes to ``system_settings``."""
    for key, value in updates.items():
        if key not in SETTING_DEFINITIONS:
            continue
        _, description = SETTING_DEFINITIONS[key]
        row = SystemSetting.query.filter_by(key=key).first()
        if row is None:
            row = SystemSetting(key=key, value=value, description=description)
            db.session.add(row)
        else:
            row.value = value
        row.updated_by_id = admin_id
    db.session.commit()
