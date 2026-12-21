"""File filtering rules for extension, size, and modification date."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from file_organizer.config import DEFAULT_EXTENSIONS, format_bytes, normalize_extensions


@dataclass(frozen=True)
class FilterResult:
    """Decision returned when evaluating a file against configured filters."""

    matched_extension: bool
    accepted: bool
    reason: str = ""


class FileFilter:
    """Evaluates candidate files against extension, size, and timestamp rules."""

    def __init__(
        self,
        extensions: tuple[str, ...] = DEFAULT_EXTENSIONS,
        min_size: int | None = None,
        max_size: int | None = None,
        modified_after: datetime | None = None,
        modified_before: datetime | None = None,
    ) -> None:
        self.extensions: frozenset[str] = frozenset(normalize_extensions(extensions))
        self.min_size = min_size
        self.max_size = max_size
        self.modified_after = modified_after
        self.modified_before = modified_before

    def matches_extension(self, path: Path) -> bool:
        """Return True if ``path`` has a target extension (case-insensitive)."""
        return path.suffix.lower() in self.extensions

    def evaluate(self, path: Path, stat_result: os.stat_result) -> FilterResult:
        """Check whether a file passes extension, size, and date criteria."""
        if not self.matches_extension(path):
            ext = path.suffix.lower() or "<no extension>"
            return FilterResult(
                matched_extension=False,
                accepted=False,
                reason=f"Extension {ext} not in target set",
            )

        file_size = stat_result.st_size
        if self.min_size is not None and file_size < self.min_size:
            return FilterResult(
                matched_extension=True,
                accepted=False,
                reason=(
                    f"Size {format_bytes(file_size)} below minimum "
                    f"{format_bytes(self.min_size)}"
                ),
            )
        if self.max_size is not None and file_size > self.max_size:
            return FilterResult(
                matched_extension=True,
                accepted=False,
                reason=(
                    f"Size {format_bytes(file_size)} exceeds maximum "
                    f"{format_bytes(self.max_size)}"
                ),
            )

        modified_dt = datetime.fromtimestamp(stat_result.st_mtime)
        if self.modified_after is not None and modified_dt < self.modified_after:
            return FilterResult(
                matched_extension=True,
                accepted=False,
                reason=(
                    f"Modified {modified_dt.isoformat(sep=' ', timespec='seconds')} "
                    f"is before {self.modified_after.isoformat(sep=' ', timespec='seconds')}"
                ),
            )
        if self.modified_before is not None and modified_dt > self.modified_before:
            return FilterResult(
                matched_extension=True,
                accepted=False,
                reason=(
                    f"Modified {modified_dt.isoformat(sep=' ', timespec='seconds')} "
                    f"is after {self.modified_before.isoformat(sep=' ', timespec='seconds')}"
                ),
            )

        return FilterResult(matched_extension=True, accepted=True)
