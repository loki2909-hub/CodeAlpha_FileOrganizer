"""Core orchestration logic for Smart File Organizer Pro."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import Self

from file_organizer.config import (
    ExecutionSummary,
    FileOperationRecord,
    OperationStatus,
    OrganizerConfig,
    format_bytes,
    redact_home_path,
)
from file_organizer.filters import FileFilter
from file_organizer.logger import close_logger_handlers, configure_logging
from file_organizer.mover import SafeFileMover
from file_organizer.reporter import ReportGenerator
from file_organizer.scanner import DirectoryScanner

ProgressCallback = Callable[[int, Path, OperationStatus], None]


class FileOrganizer:
    """Coordinates scanning, filtering, safe movement, logging, and reporting.

    Supports use as a context manager to ensure log handlers are cleanly closed:

        with FileOrganizer(config) as organizer:
            summary = organizer.run()
    """

    def __init__(
        self,
        config: OrganizerConfig,
        *,
        logger: logging.Logger | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> None:
        self.config = config
        self._owns_logger = logger is None
        if logger is None:
            self.logger, self.log_path = configure_logging(
                verbose=config.verbose,
                quiet=config.quiet,
                log_dir=config.log_dir,
            )
        else:
            self.logger = logger
            self.log_path = None
        self._progress_callback = progress_callback

        self.scanner = DirectoryScanner(
            source=config.source,
            destination=config.destination,
            recursive=config.recursive,
            follow_symlinks=config.follow_symlinks,
            logger=self.logger,
        )
        self.file_filter = FileFilter(
            extensions=config.extensions,
            min_size=config.min_size,
            max_size=config.max_size,
            modified_after=config.modified_after,
            modified_before=config.modified_before,
        )
        self.mover = SafeFileMover(
            destination=config.destination,
            dry_run=config.dry_run,
            logger=self.logger,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Release logger file handles created by this organizer instance."""
        if self._owns_logger:
            close_logger_handlers(self.logger)

    def _display_path(self, path: Path, base: Path) -> str:
        try:
            rel = path.relative_to(base)
            return rel.as_posix()
        except ValueError:
            return redact_home_path(path)

    def _now_iso(self) -> str:
        return datetime.now().isoformat(timespec="seconds")

    def run(self) -> ExecutionSummary:
        """Execute the configured organization workflow and return a summary."""
        start_time = time.perf_counter()
        summary = ExecutionSummary(
            execution_timestamp=self._now_iso(),
            source=redact_home_path(self.config.source),
            destination=redact_home_path(self.config.destination),
            dry_run=self.config.dry_run,
            recursive=self.config.recursive,
            extensions=self.config.extensions,
        )

        mode_label = "DRY-RUN" if self.config.dry_run else "EXECUTE"
        self.logger.info(
            "Starting %s scan | source=%s | destination=%s | recursive=%s | extensions=%s",
            mode_label,
            summary.source,
            summary.destination,
            self.config.recursive,
            ", ".join(self.config.extensions),
        )

        if self.config.destination_inside_source:
            self.logger.info(
                "Destination is inside source; destination tree will be excluded during scan."
            )

        # Validate source and destination before scanning/moving files.
        self.scanner.validate_source()
        self.mover.ensure_destination()

        processed_index = 0
        for entry in self.scanner.scan():
            summary.total_scanned += 1
            processed_index += 1

            if entry.is_symlink:
                summary.symlinks_skipped += 1
                summary.skipped_files += 1
                self.logger.debug(
                    "Skipped symlink: %s",
                    self._display_path(entry.path, self.config.source),
                )
                continue

            if entry.error is not None or entry.stat_result is None:
                summary.failed_files += 1
                record = FileOperationRecord(
                    source_path=self._display_path(entry.path, self.config.source),
                    destination_path=None,
                    filename=entry.path.name,
                    destination_name=None,
                    extension=entry.path.suffix.lower(),
                    size_bytes=0,
                    status=OperationStatus.FAILED,
                    reason=entry.error or "Failed to inspect file metadata.",
                    timestamp=self._now_iso(),
                )
                summary.records.append(record)
                if self._progress_callback is not None:
                    self._progress_callback(processed_index, entry.path, OperationStatus.FAILED)
                continue

            filter_result = self.file_filter.evaluate(entry.path, entry.stat_result)
            if not filter_result.matched_extension:
                summary.unrelated_files += 1
                summary.skipped_files += 1
                self.logger.debug(
                    "Ignored unrelated file: %s (%s)",
                    self._display_path(entry.path, self.config.source),
                    filter_result.reason,
                )
                continue

            summary.files_detected += 1
            if not filter_result.accepted:
                summary.filtered_out_files += 1
                summary.skipped_files += 1
                record = FileOperationRecord(
                    source_path=self._display_path(entry.path, self.config.source),
                    destination_path=None,
                    filename=entry.path.name,
                    destination_name=None,
                    extension=entry.path.suffix.lower(),
                    size_bytes=entry.stat_result.st_size,
                    status=OperationStatus.SKIPPED,
                    reason=filter_result.reason,
                    timestamp=self._now_iso(),
                )
                summary.records.append(record)
                self.logger.info(
                    "Skipped %s (%s)",
                    entry.path.name,
                    filter_result.reason,
                )
                if self._progress_callback is not None:
                    self._progress_callback(processed_index, entry.path, OperationStatus.SKIPPED)
                continue

            move_result = self.mover.move_file(entry.path, size_bytes=entry.stat_result.st_size)
            if move_result.renamed_for_duplicate:
                summary.duplicate_conflicts += 1

            dest_display = (
                self._display_path(move_result.destination_path, self.config.destination)
                if move_result.destination_path is not None
                else None
            )
            dest_name = (
                move_result.destination_path.name
                if move_result.destination_path is not None
                else None
            )

            record = FileOperationRecord(
                source_path=self._display_path(entry.path, self.config.source),
                destination_path=dest_display,
                filename=entry.path.name,
                destination_name=dest_name,
                extension=entry.path.suffix.lower(),
                size_bytes=move_result.size_bytes,
                status=move_result.status,
                renamed_for_duplicate=move_result.renamed_for_duplicate,
                reason=move_result.reason,
                timestamp=self._now_iso(),
            )
            summary.records.append(record)

            if move_result.status == OperationStatus.MOVED:
                summary.moved_files += 1
                summary.total_bytes_moved += move_result.size_bytes
                rename_note = (
                    " (renamed to avoid overwrite)" if move_result.renamed_for_duplicate else ""
                )
                self.logger.info(
                    "Moved %s -> %s (%s)%s",
                    entry.path.name,
                    dest_name,
                    format_bytes(move_result.size_bytes),
                    rename_note,
                )
            elif move_result.status == OperationStatus.WOULD_MOVE:
                summary.would_move_files += 1
                summary.total_bytes_planned += move_result.size_bytes
                rename_note = (
                    " (would rename duplicate)" if move_result.renamed_for_duplicate else ""
                )
                self.logger.info(
                    "[DRY-RUN] Would move %s -> %s (%s)%s",
                    entry.path.name,
                    dest_name,
                    format_bytes(move_result.size_bytes),
                    rename_note,
                )
            else:
                summary.failed_files += 1
                self.logger.error(
                    "Failed to move %s: %s",
                    entry.path.name,
                    move_result.reason,
                )

            if self._progress_callback is not None:
                self._progress_callback(processed_index, entry.path, move_result.status)

        summary.errors.extend(self.scanner.scan_errors)
        summary.duration_seconds = time.perf_counter() - start_time

        if self.config.generate_reports and self.config.report_dir is not None:
            try:
                generator = ReportGenerator(
                    report_dir=self.config.report_dir,
                    formats=self.config.report_formats,
                )
                generated = generator.generate(summary)
                summary.report_paths = {
                    fmt: redact_home_path(path) for fmt, path in generated.items()
                }
                self.logger.info(
                    "Generated reports: %s",
                    ", ".join(
                        f"{fmt.upper()}={path}" for fmt, path in summary.report_paths.items()
                    ),
                )
            except OSError as exc:
                msg = f"Failed to write execution reports: {exc}"
                summary.errors.append(msg)
                self.logger.error(msg)

        if self.log_path is not None:
            self.logger.debug("Completed run. Log saved to %s", redact_home_path(self.log_path))

        return summary
