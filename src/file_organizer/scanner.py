"""Safe, efficient directory traversal with symlink and destination guards."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from file_organizer.config import is_same_or_descendant, redact_home_path
from file_organizer.exceptions import (
    InvalidPathError,
    PermissionDeniedError,
    SourceNotFoundError,
)


@dataclass(frozen=True)
class ScannedEntry:
    """Represents a single discovered regular file or skipped symlink entry."""

    path: Path
    stat_result: os.stat_result | None
    is_symlink: bool = False
    error: str | None = None


class DirectoryScanner:
    """Traverses a source directory safely using ``os.scandir``.

    Protections:
    - Always skips the destination directory tree if nested under source.
    - Never follows directory symlinks when ``follow_symlinks`` is False.
    - Guards against symlink cycles using ``(st_dev, st_ino)`` tracking when enabled.
    - Yields entries in deterministic sorted order per directory.
    - Never processes the same file identity twice.
    """

    def __init__(
        self,
        source: Path,
        destination: Path,
        *,
        recursive: bool = False,
        follow_symlinks: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        self.source = source.expanduser().resolve(strict=False)
        self.destination = destination.expanduser().resolve(strict=False)
        self.recursive = recursive
        self.follow_symlinks = follow_symlinks
        self._logger = logger or logging.getLogger(__name__)
        self.scan_errors: list[str] = []

    def validate_source(self) -> None:
        """Ensure the source directory exists, is a directory, and is readable."""
        if not self.source.exists():
            raise SourceNotFoundError(
                f"Source directory does not exist: {redact_home_path(self.source)}"
            )
        if not self.source.is_dir():
            raise InvalidPathError(
                f"Source path is not a directory: {redact_home_path(self.source)}"
            )
        try:
            with os.scandir(self.source):
                pass
        except PermissionError as exc:
            raise PermissionDeniedError(
                f"Permission denied accessing source directory: {redact_home_path(self.source)}"
            ) from exc
        except OSError as exc:
            raise InvalidPathError(
                f"Cannot read source directory {redact_home_path(self.source)}: {exc}"
            ) from exc

    def _is_destination_tree(self, candidate: Path) -> bool:
        resolved = candidate.resolve(strict=False)
        return is_same_or_descendant(resolved, self.destination)

    def _directory_key(self, path: Path) -> tuple[int, int] | str:
        try:
            st = os.stat(path)
            if st.st_ino:
                return (st.st_dev, st.st_ino)
        except OSError:
            pass
        return os.path.normcase(str(path.resolve(strict=False)))

    def scan(self) -> Iterator[ScannedEntry]:
        """Yield discovered files from the source directory without modifying disk."""
        self.validate_source()
        self.scan_errors.clear()

        visited_dirs: set[tuple[int, int] | str] = set()
        seen_files: set[tuple[int, int] | str] = set()
        yield from self._scan_dir(self.source, visited_dirs, seen_files)

    def _scan_dir(
        self,
        directory: Path,
        visited_dirs: set[tuple[int, int] | str],
        seen_files: set[tuple[int, int] | str],
    ) -> Iterator[ScannedEntry]:
        dir_key = self._directory_key(directory)
        if dir_key in visited_dirs:
            self._logger.debug(
                "Skipping already visited directory: %s", redact_home_path(directory)
            )
            return
        visited_dirs.add(dir_key)

        try:
            with os.scandir(directory) as it:
                entries = sorted(it, key=lambda e: os.path.normcase(e.name))
        except PermissionError as exc:
            message = f"Permission denied reading directory {redact_home_path(directory)}: {exc}"
            self.scan_errors.append(message)
            self._logger.error(message)
            return
        except FileNotFoundError as exc:
            message = f"Directory disappeared during scan {redact_home_path(directory)}: {exc}"
            self.scan_errors.append(message)
            self._logger.warning(message)
            return
        except OSError as exc:
            message = f"Error reading directory {redact_home_path(directory)}: {exc}"
            self.scan_errors.append(message)
            self._logger.error(message)
            return

        subdirs: list[Path] = []
        for entry in entries:
            entry_path = Path(entry.path)
            try:
                is_link = entry.is_symlink()
                if is_link and not self.follow_symlinks:
                    self._logger.debug(
                        "Skipping symlink entry: %s", redact_home_path(entry_path)
                    )
                    # Only report file symlinks as skipped files; ignore symlinked dirs silently
                    if entry.is_dir(follow_symlinks=True):
                        self._logger.debug(
                            "Not recursing into symlinked directory: %s",
                            redact_home_path(entry_path),
                        )
                        continue
                    yield ScannedEntry(path=entry_path, stat_result=None, is_symlink=True)
                    continue

                if entry.is_dir(follow_symlinks=self.follow_symlinks):
                    if self.recursive:
                        if self._is_destination_tree(entry_path):
                            self._logger.debug(
                                "Excluding destination directory from scan: %s",
                                redact_home_path(entry_path),
                            )
                            continue
                        subdirs.append(entry_path)
                    continue

                if not entry.is_file(follow_symlinks=self.follow_symlinks):
                    continue

                if self._is_destination_tree(entry_path.parent):
                    self._logger.debug(
                        "Excluding file inside destination directory: %s",
                        redact_home_path(entry_path),
                    )
                    continue

                stat_result = entry.stat(follow_symlinks=self.follow_symlinks)
                file_key: tuple[int, int] | str = (
                    (stat_result.st_dev, stat_result.st_ino)
                    if stat_result.st_ino
                    else os.path.normcase(str(entry_path.resolve(strict=False)))
                )
                if file_key in seen_files:
                    self._logger.debug(
                        "Skipping duplicate file reference: %s",
                        redact_home_path(entry_path),
                    )
                    continue
                seen_files.add(file_key)

                yield ScannedEntry(path=entry_path, stat_result=stat_result)
            except FileNotFoundError:
                self._logger.warning(
                    "Entry disappeared during scan: %s", redact_home_path(entry_path)
                )
            except PermissionError as exc:
                msg = f"Permission denied inspecting {redact_home_path(entry_path)}: {exc}"
                self.scan_errors.append(msg)
                self._logger.error(msg)
                yield ScannedEntry(path=entry_path, stat_result=None, error=msg)
            except OSError as exc:
                msg = f"OS error inspecting {redact_home_path(entry_path)}: {exc}"
                self.scan_errors.append(msg)
                self._logger.error(msg)
                yield ScannedEntry(path=entry_path, stat_result=None, error=msg)

        for subdir in subdirs:
            yield from self._scan_dir(subdir, visited_dirs, seen_files)
