"""Collision-safe, metadata-preserving file movement engine."""

from __future__ import annotations

import errno
import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from file_organizer.config import OperationStatus, format_bytes, redact_home_path
from file_organizer.exceptions import (
    DestinationError,
    FileMoveError,
    InsufficientStorageError,
    PathSafetyError,
    PermissionDeniedError,
)


@dataclass(frozen=True)
class MoveResult:
    """Outcome returned by ``SafeFileMover.move_file``."""

    status: OperationStatus
    destination_path: Path | None
    size_bytes: int
    renamed_for_duplicate: bool = False
    reason: str = ""


class SafeFileMover:
    """Moves files safely without overwriting existing files or losing data.

    Strategy:
    1. Resolve a unique destination filename when a conflict exists.
    2. In dry-run mode, reserve the planned name in memory without disk writes.
    3. For real moves, try an atomic hard-link + source unlink first so no
       existing file can ever be overwritten.
    4. If hard-linking is unsupported or crosses filesystems, verify free disk
       space with ``shutil.disk_usage``, create the destination exclusively
       (``O_EXCL``), copy contents via ``shutil.copyfileobj``, copy metadata via
       ``shutil.copystat``, verify byte size, and only then remove the source.
    5. Roll back the destination file if copying, verification, or unlinking
       fails so neither duplicate junk nor data loss occurs.
    """

    def __init__(
        self,
        destination: Path,
        *,
        dry_run: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        self.destination = destination.expanduser().resolve(strict=False)
        self.dry_run = dry_run
        self._logger = logger or logging.getLogger(__name__)
        self._reserved_names: set[str] = set()

    def ensure_destination(self) -> None:
        """Validate or create the destination directory."""
        if self.destination.exists() and not self.destination.is_dir():
            raise DestinationError(
                f"Destination path exists and is not a directory: "
                f"{redact_home_path(self.destination)}"
            )

        if self.dry_run:
            return

        try:
            self.destination.mkdir(parents=True, exist_ok=True)
        except PermissionError as exc:
            raise PermissionDeniedError(
                f"Permission denied creating destination directory: "
                f"{redact_home_path(self.destination)}"
            ) from exc
        except OSError as exc:
            raise DestinationError(
                f"Failed to create destination directory "
                f"{redact_home_path(self.destination)}: {exc}"
            ) from exc

        if not self.destination.is_dir():
            raise DestinationError(
                f"Destination is not a usable directory: {redact_home_path(self.destination)}"
            )

    def _name_key(self, filename: str) -> str:
        return os.path.normcase(filename)

    def _candidate_exists(self, candidate: Path) -> bool:
        if self._name_key(candidate.name) in self._reserved_names:
            return True
        if self.destination.exists():
            return candidate.exists() or candidate.is_symlink()
        return False

    def resolve_destination_path(
        self,
        source_path: Path,
        *,
        start_counter: int = 1,
    ) -> tuple[Path, bool, int]:
        """Find a unique destination path for ``source_path``.

        Returns:
            ``(candidate_path, was_renamed_for_duplicate, next_counter)``
        """
        base_candidate = self.destination / source_path.name
        if start_counter == 1 and not self._candidate_exists(base_candidate):
            return base_candidate, False, 1

        stem = source_path.stem
        suffix = source_path.suffix
        counter = start_counter
        while True:
            candidate = self.destination / f"{stem}_{counter}{suffix}"
            if not self._candidate_exists(candidate):
                return candidate, True, counter + 1
            counter += 1

    def _check_storage(self, required_bytes: int) -> None:
        if not self.destination.exists():
            return
        usage = shutil.disk_usage(self.destination)
        if usage.free < required_bytes:
            raise InsufficientStorageError(
                f"Insufficient storage space: need {format_bytes(required_bytes)}, "
                f"available {format_bytes(usage.free)}."
            )

    def _move_via_copy(self, source_path: Path, target_path: Path, size_bytes: int) -> None:
        self._check_storage(size_bytes)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        fd = os.open(target_path, flags, 0o666)
        copied_created = True
        try:
            with os.fdopen(fd, "wb") as dst_file, source_path.open("rb") as src_file:
                shutil.copyfileobj(src_file, dst_file)
            shutil.copystat(source_path, target_path)

            copied_size = target_path.stat().st_size
            if copied_size != size_bytes:
                raise FileMoveError(
                    f"Size mismatch after copying {source_path.name}: "
                    f"expected {size_bytes} bytes, got {copied_size} bytes."
                )

            source_path.unlink()
            copied_created = False
        finally:
            if copied_created:
                self._safe_unlink(target_path)

    def _safe_unlink(self, path: Path) -> None:
        try:
            if path.exists() or path.is_symlink():
                path.unlink()
        except OSError as exc:
            self._logger.warning(
                "Could not roll back temporary destination file %s: %s",
                redact_home_path(path),
                exc,
            )

    def _try_hardlink_move(self, source_path: Path, target_path: Path) -> bool:
        """Attempt atomic hard-link + unlink move.

        Returns True if completed, False if caller should fall back to copy move.
        Raises FileExistsError if the target already exists.
        """
        try:
            os.link(source_path, target_path)
        except FileExistsError:
            raise
        except OSError as exc:
            if exc.errno in (errno.EXDEV, errno.EPERM, errno.ENOSYS, errno.ENOTSUP, errno.EACCES):
                return False
            # On Windows, unsupported filesystem or cross-volume raises WinError 17 / 1 / 5
            if getattr(exc, "winerror", None) in (1, 5, 17, 50, 1142):
                return False
            raise

        try:
            source_path.unlink()
        except OSError as exc:
            self._safe_unlink(target_path)
            raise PermissionError(
                f"Source file is locked or cannot be removed: {source_path.name} ({exc})"
            ) from exc
        return True

    def move_file(self, source_path: Path, size_bytes: int | None = None) -> MoveResult:
        """Move a single file into the destination folder safely."""
        src_resolved = source_path.expanduser().resolve(strict=False)

        if size_bytes is None:
            try:
                size_bytes = src_resolved.stat().st_size
            except FileNotFoundError:
                return MoveResult(
                    status=OperationStatus.FAILED,
                    destination_path=None,
                    size_bytes=0,
                    reason=f"File disappeared before move: {source_path.name}",
                )
            except OSError as exc:
                return MoveResult(
                    status=OperationStatus.FAILED,
                    destination_path=None,
                    size_bytes=0,
                    reason=f"Cannot stat source file: {exc}",
                )

        if self.dry_run:
            target_path, renamed, _ = self.resolve_destination_path(src_resolved)
            if os.path.normcase(str(src_resolved)) == os.path.normcase(str(target_path)):
                raise PathSafetyError(
                    f"Refusing to move file onto itself: {redact_home_path(src_resolved)}"
                )
            self._reserved_names.add(self._name_key(target_path.name))
            return MoveResult(
                status=OperationStatus.WOULD_MOVE,
                destination_path=target_path,
                size_bytes=size_bytes,
                renamed_for_duplicate=renamed,
                reason="Renamed due to duplicate filename" if renamed else "Dry-run preview",
            )

        self.ensure_destination()
        counter = 1
        renamed_ever = False
        while True:
            target_path, renamed, next_counter = self.resolve_destination_path(
                src_resolved,
                start_counter=counter,
            )
            renamed_ever = renamed_ever or renamed

            if os.path.normcase(str(src_resolved)) == os.path.normcase(str(target_path)):
                raise PathSafetyError(
                    f"Refusing to move file onto itself: {redact_home_path(src_resolved)}"
                )

            try:
                if not self._try_hardlink_move(src_resolved, target_path):
                    self._move_via_copy(src_resolved, target_path, size_bytes)
                self._reserved_names.add(self._name_key(target_path.name))
                return MoveResult(
                    status=OperationStatus.MOVED,
                    destination_path=target_path,
                    size_bytes=size_bytes,
                    renamed_for_duplicate=renamed_ever,
                    reason="Renamed due to duplicate filename" if renamed_ever else "",
                )
            except FileExistsError:
                # Another file claimed target_path between check and create; retry.
                self._reserved_names.add(self._name_key(target_path.name))
                counter = next_counter
                renamed_ever = True
                continue
            except FileNotFoundError:
                return MoveResult(
                    status=OperationStatus.FAILED,
                    destination_path=None,
                    size_bytes=size_bytes,
                    reason=f"File disappeared during move: {source_path.name}",
                )
            except InsufficientStorageError as exc:
                return MoveResult(
                    status=OperationStatus.FAILED,
                    destination_path=None,
                    size_bytes=size_bytes,
                    reason=str(exc),
                )
            except PermissionError as exc:
                return MoveResult(
                    status=OperationStatus.FAILED,
                    destination_path=None,
                    size_bytes=size_bytes,
                    reason=f"Permission denied or file locked: {exc}",
                )
            except FileMoveError as exc:
                return MoveResult(
                    status=OperationStatus.FAILED,
                    destination_path=None,
                    size_bytes=size_bytes,
                    reason=str(exc),
                )
            except OSError as exc:
                if exc.errno == errno.ENOSPC:
                    return MoveResult(
                        status=OperationStatus.FAILED,
                        destination_path=None,
                        size_bytes=size_bytes,
                        reason=f"Insufficient storage space: {exc}",
                    )
                return MoveResult(
                    status=OperationStatus.FAILED,
                    destination_path=None,
                    size_bytes=size_bytes,
                    reason=f"Unexpected filesystem error: {exc}",
                )
