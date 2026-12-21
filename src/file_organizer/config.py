"""Configuration dataclasses, defaults, and value-parsing helpers."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Final

from file_organizer.exceptions import ConfigurationError, InvalidPathError, PathSafetyError

APP_NAME: Final[str] = "Smart File Organizer Pro"
APP_VERSION: Final[str] = "1.0.0"
DEFAULT_EXTENSIONS: Final[tuple[str, ...]] = (".jpg", ".jpeg")
DEFAULT_LOG_DIR: Final[Path] = Path("logs")
DEFAULT_REPORT_DIR: Final[Path] = Path("reports")
DEFAULT_LOG_FILE: Final[str] = "file_organizer.log"
DEFAULT_REPORT_FORMATS: Final[tuple[str, ...]] = ("txt", "csv", "json")
VALID_REPORT_FORMATS: Final[frozenset[str]] = frozenset({"txt", "csv", "json"})

_SIZE_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"^\s*(\d+(?:\.\d+)?)\s*(B|KB|MB|GB|TB|K|M|G|T)?\s*$",
    re.IGNORECASE,
)
_SIZE_MULTIPLIERS: Final[dict[str, int]] = {
    "": 1,
    "B": 1,
    "K": 1024,
    "KB": 1024,
    "M": 1024**2,
    "MB": 1024**2,
    "G": 1024**3,
    "GB": 1024**3,
    "T": 1024**4,
    "TB": 1024**4,
}


class OperationStatus(StrEnum):
    """Outcome status for an individual file operation."""

    MOVED = "moved"
    WOULD_MOVE = "would_move"
    SKIPPED = "skipped"
    FAILED = "failed"


def normalize_extensions(extensions: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Normalize file extensions to deduplicated lowercase values with leading dots.

    Raises:
        ConfigurationError: If no extensions are provided or any entry is invalid.
    """
    if not extensions:
        raise ConfigurationError("At least one file extension must be specified.")

    normalized: list[str] = []
    seen: set[str] = set()
    for raw in extensions:
        cleaned = raw.strip().lower()
        if not cleaned or cleaned == ".":
            raise ConfigurationError(f"Invalid file extension: {raw!r}")
        if not cleaned.startswith("."):
            cleaned = f".{cleaned}"
        if any(sep in cleaned for sep in ("/", "\\", "\x00")) or len(cleaned) < 2:
            raise ConfigurationError(f"Invalid file extension: {raw!r}")
        if cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return tuple(normalized)


def normalize_report_formats(formats: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Normalize and validate requested report export formats."""
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in formats:
        cleaned = raw.strip().lower()
        if cleaned not in VALID_REPORT_FORMATS:
            valid = ", ".join(sorted(VALID_REPORT_FORMATS))
            raise ConfigurationError(
                f"Unsupported report format: {raw!r}. Choose from: {valid}."
            )
        if cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return tuple(normalized)


def parse_size_bytes(raw_value: str) -> int:
    """Parse a byte size string such as ``1024``, ``10KB``, ``2.5MB``, or ``1G``.

    Uses binary (1024-based) units.

    Raises:
        ConfigurationError: If the string cannot be parsed as a non-negative size.
    """
    match = _SIZE_PATTERN.match(raw_value)
    if not match:
        raise ConfigurationError(
            f"Invalid file size {raw_value!r}. Expected a non-negative number with optional "
            "unit (B, KB, MB, GB, TB)."
        )
    amount = float(match.group(1))
    unit = (match.group(2) or "").upper()
    return int(amount * _SIZE_MULTIPLIERS[unit])


def parse_date_filter(raw_value: str, *, end_of_day: bool = False) -> datetime:
    """Parse an ISO date (``YYYY-MM-DD``) or datetime string for filtering.

    When ``end_of_day`` is True and only a calendar date is given, the returned
    datetime is set to ``23:59:59.999999`` so the entire date is included.

    Raises:
        ConfigurationError: If the value is not a valid date or ISO datetime.
    """
    cleaned = raw_value.strip()
    if not cleaned:
        raise ConfigurationError("Date filter value cannot be empty.")

    try:
        if len(cleaned) == 10 and cleaned[4] == "-" and cleaned[7] == "-":
            parsed = datetime.strptime(cleaned, "%Y-%m-%d")
            if end_of_day:
                return parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
            return parsed
        parsed = datetime.fromisoformat(cleaned)
        # Convert timezone-aware values to naive local time for consistent comparison
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone().replace(tzinfo=None)
        return parsed
    except ValueError as exc:
        raise ConfigurationError(
            f"Invalid date {raw_value!r}. Use YYYY-MM-DD or ISO-8601 format."
        ) from exc


def format_bytes(size_bytes: int) -> str:
    """Format a byte count as a human-readable string."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    value = float(size_bytes)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024.0 or unit == "TB":
            return f"{value:.2f} {unit}"
    return f"{value:.2f} TB"


def redact_home_path(path: Path | str) -> str:
    """Redact the current user's home directory prefix to avoid leaking profile paths."""
    raw = str(path)
    try:
        home_str = str(Path.home().resolve())
    except RuntimeError:
        return raw

    raw_norm = os.path.normcase(raw)
    home_norm = os.path.normcase(home_str)
    if raw_norm == home_norm:
        return "~"
    prefix = home_norm if home_norm.endswith(os.sep) else f"{home_norm}{os.sep}"
    if raw_norm.startswith(prefix):
        suffix = raw[len(home_str) :].lstrip("\\/")
        return f"~/{suffix.replace(os.sep, '/')}" if suffix else "~"
    return raw


def is_same_or_descendant(candidate: Path, parent: Path) -> bool:
    """Return True if ``candidate`` is the same path as or nested inside ``parent``."""
    cand_norm = os.path.normcase(str(candidate))
    parent_norm = os.path.normcase(str(parent))
    if cand_norm == parent_norm:
        return True
    prefix = parent_norm if parent_norm.endswith(os.sep) else f"{parent_norm}{os.sep}"
    return cand_norm.startswith(prefix)


@dataclass(frozen=True)
class OrganizerConfig:
    """Validated runtime configuration for a file organization job."""

    source: Path
    destination: Path
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS
    recursive: bool = False
    dry_run: bool = False
    verbose: bool = False
    quiet: bool = False
    min_size: int | None = None
    max_size: int | None = None
    modified_after: datetime | None = None
    modified_before: datetime | None = None
    follow_symlinks: bool = False
    log_dir: Path | None = DEFAULT_LOG_DIR
    report_dir: Path | None = DEFAULT_REPORT_DIR
    report_formats: tuple[str, ...] = DEFAULT_REPORT_FORMATS
    generate_reports: bool = True

    def __post_init__(self) -> None:
        if not str(self.source).strip():
            raise InvalidPathError("Source path cannot be empty.")
        if not str(self.destination).strip():
            raise InvalidPathError("Destination path cannot be empty.")
        if "\x00" in str(self.source) or "\x00" in str(self.destination):
            raise InvalidPathError("Paths must not contain null characters.")

        resolved_source = self.source.expanduser().resolve(strict=False)
        resolved_dest = self.destination.expanduser().resolve(strict=False)
        object.__setattr__(self, "source", resolved_source)
        object.__setattr__(self, "destination", resolved_dest)

        object.__setattr__(self, "extensions", normalize_extensions(self.extensions))
        object.__setattr__(
            self,
            "report_formats",
            normalize_report_formats(self.report_formats) if self.generate_reports else (),
        )

        if self.min_size is not None and self.min_size < 0:
            raise ConfigurationError("Minimum file size cannot be negative.")
        if self.max_size is not None and self.max_size < 0:
            raise ConfigurationError("Maximum file size cannot be negative.")
        if (
            self.min_size is not None
            and self.max_size is not None
            and self.min_size > self.max_size
        ):
            raise ConfigurationError("Minimum file size cannot exceed maximum file size.")
        if (
            self.modified_after is not None
            and self.modified_before is not None
            and self.modified_after > self.modified_before
        ):
            raise ConfigurationError(
                "Start date (--after) cannot be later than end date (--before)."
            )

        if os.path.normcase(str(resolved_source)) == os.path.normcase(str(resolved_dest)):
            raise PathSafetyError("Source and destination directories must not be identical.")

    @property
    def destination_inside_source(self) -> bool:
        """Return True if the destination folder is nested inside the source folder."""
        return is_same_or_descendant(self.destination, self.source)


@dataclass(frozen=True)
class FileOperationRecord:
    """Audit record describing the outcome for a single candidate file."""

    source_path: str
    destination_path: str | None
    filename: str
    destination_name: str | None
    extension: str
    size_bytes: int
    status: OperationStatus
    renamed_for_duplicate: bool = False
    reason: str = ""
    timestamp: str = ""


@dataclass
class ExecutionSummary:
    """Aggregated statistics and per-file records for an organizer run."""

    execution_timestamp: str
    source: str
    destination: str
    dry_run: bool
    recursive: bool
    extensions: tuple[str, ...]
    total_scanned: int = 0
    files_detected: int = 0
    moved_files: int = 0
    would_move_files: int = 0
    skipped_files: int = 0
    unrelated_files: int = 0
    filtered_out_files: int = 0
    symlinks_skipped: int = 0
    failed_files: int = 0
    duplicate_conflicts: int = 0
    total_bytes_moved: int = 0
    total_bytes_planned: int = 0
    duration_seconds: float = 0.0
    records: list[FileOperationRecord] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    report_paths: dict[str, str] = field(default_factory=dict)

    @property
    def has_failures(self) -> bool:
        """Return True if any file operation or directory scan error failed."""
        return self.failed_files > 0 or bool(self.errors)

    def to_dict(self) -> dict[str, object]:
        """Serialize the summary into a JSON-compatible dictionary."""
        return {
            "application": APP_NAME,
            "version": APP_VERSION,
            "execution_timestamp": self.execution_timestamp,
            "mode": "dry-run" if self.dry_run else "execute",
            "recursive": self.recursive,
            "extensions": list(self.extensions),
            "source": self.source,
            "destination": self.destination,
            "statistics": {
                "total_files_scanned": self.total_scanned,
                "matching_files_detected": self.files_detected,
                "moved_files": self.moved_files,
                "would_move_files": self.would_move_files,
                "skipped_files": self.skipped_files,
                "unrelated_files": self.unrelated_files,
                "filtered_out_files": self.filtered_out_files,
                "symlinks_skipped": self.symlinks_skipped,
                "failed_operations": self.failed_files,
                "duplicate_conflicts": self.duplicate_conflicts,
                "total_bytes_moved": self.total_bytes_moved,
                "total_data_moved_human": format_bytes(self.total_bytes_moved),
                "total_bytes_planned": self.total_bytes_planned,
                "total_data_planned_human": format_bytes(self.total_bytes_planned),
                "duration_seconds": round(self.duration_seconds, 6),
            },
            "errors": list(self.errors),
            "operations": [
                {
                    "timestamp": rec.timestamp,
                    "status": rec.status.value,
                    "filename": rec.filename,
                    "destination_name": rec.destination_name,
                    "source_path": rec.source_path,
                    "destination_path": rec.destination_path,
                    "extension": rec.extension,
                    "size_bytes": rec.size_bytes,
                    "renamed_for_duplicate": rec.renamed_for_duplicate,
                    "reason": rec.reason,
                }
                for rec in self.records
            ],
        }
