"""Execution summary formatting and TXT/CSV/JSON report generation."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from file_organizer.config import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_REPORT_FORMATS,
    ExecutionSummary,
    format_bytes,
    normalize_report_formats,
)


def format_summary_text(summary: ExecutionSummary) -> str:
    """Render a clean, human-readable summary report."""
    mode_label = "DRY-RUN (Preview Only - No Files Modified)" if summary.dry_run else "EXECUTE"
    data_label = (
        format_bytes(summary.total_bytes_planned)
        if summary.dry_run
        else format_bytes(summary.total_bytes_moved)
    )
    moved_label = "Would Move" if summary.dry_run else "Successfully Moved"
    moved_count = summary.would_move_files if summary.dry_run else summary.moved_files

    lines = [
        "=" * 64,
        f"{APP_NAME} v{APP_VERSION} - Execution Summary",
        "=" * 64,
        f"Timestamp          : {summary.execution_timestamp}",
        f"Mode               : {mode_label}",
        f"Recursive          : {'Yes' if summary.recursive else 'No'}",
        f"Extensions         : {', '.join(summary.extensions)}",
        f"Source             : {summary.source}",
        f"Destination        : {summary.destination}",
        "-" * 64,
        f"Total Scanned      : {summary.total_scanned}",
        f"Matching Detected  : {summary.files_detected}",
        f"{moved_label:<19}: {moved_count}",
        f"Skipped Files      : {summary.skipped_files} "
        f"(unrelated: {summary.unrelated_files}, "
        f"filtered: {summary.filtered_out_files}, "
        f"symlinks: {summary.symlinks_skipped})",
        f"Duplicate Conflicts: {summary.duplicate_conflicts}",
        f"Failed Operations  : {summary.failed_files}",
        f"{('Total Data Planned' if summary.dry_run else 'Total Data Moved'):<19}: {data_label}",
        f"Execution Duration : {summary.duration_seconds:.4f}s",
        "=" * 64,
    ]

    if summary.errors:
        lines.append("Errors:")
        for error in summary.errors:
            lines.append(f"  - {error}")
        lines.append("=" * 64)

    if summary.records:
        lines.append("Operation Details:")
        for rec in summary.records:
            status_tag = rec.status.value.upper()
            target = rec.destination_name or "-"
            extra = f" | {rec.reason}" if rec.reason else ""
            lines.append(
                f"  [{status_tag:<10}] {rec.filename} -> {target} "
                f"({format_bytes(rec.size_bytes)}){extra}"
            )
        lines.append("=" * 64)

    return "\n".join(lines)


class ReportGenerator:
    """Writes execution summaries to JSON, CSV, and TXT report files."""

    def __init__(
        self,
        report_dir: Path,
        formats: tuple[str, ...] = DEFAULT_REPORT_FORMATS,
    ) -> None:
        self.report_dir = report_dir.expanduser().resolve(strict=False)
        self.formats = normalize_report_formats(formats)

    def _build_stem(self, summary: ExecutionSummary) -> str:
        try:
            dt = datetime.fromisoformat(summary.execution_timestamp)
            stamp = dt.strftime("%Y%m%d_%H%M%S_%f")
        except ValueError:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        mode = "dryrun" if summary.dry_run else "run"
        return f"report_{mode}_{stamp}"

    def generate(self, summary: ExecutionSummary) -> dict[str, Path]:
        """Generate all configured report formats and return ``{format: path}``."""
        self.report_dir.mkdir(parents=True, exist_ok=True)
        stem = self._build_stem(summary)
        generated: dict[str, Path] = {}

        if "json" in self.formats:
            json_path = self.report_dir / f"{stem}.json"
            json_path.write_text(
                json.dumps(summary.to_dict(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            generated["json"] = json_path

        if "csv" in self.formats:
            csv_path = self.report_dir / f"{stem}.csv"
            self._write_csv(csv_path, summary)
            generated["csv"] = csv_path

        if "txt" in self.formats:
            txt_path = self.report_dir / f"{stem}.txt"
            txt_path.write_text(format_summary_text(summary) + "\n", encoding="utf-8")
            generated["txt"] = txt_path

        return generated

    def _write_csv(self, path: Path, summary: ExecutionSummary) -> None:
        fieldnames = [
            "execution_timestamp",
            "mode",
            "source_root",
            "destination_root",
            "operation_timestamp",
            "status",
            "filename",
            "destination_name",
            "source_path",
            "destination_path",
            "extension",
            "size_bytes",
            "renamed_for_duplicate",
            "reason",
            "duration_seconds",
        ]
        mode = "dry-run" if summary.dry_run else "execute"
        duration = round(summary.duration_seconds, 6)

        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            if not summary.records:
                writer.writerow(
                    {
                        "execution_timestamp": summary.execution_timestamp,
                        "mode": mode,
                        "source_root": summary.source,
                        "destination_root": summary.destination,
                        "operation_timestamp": "",
                        "status": "summary",
                        "filename": "",
                        "destination_name": "",
                        "source_path": "",
                        "destination_path": "",
                        "extension": "",
                        "size_bytes": 0,
                        "renamed_for_duplicate": False,
                        "reason": (
                            f"scanned={summary.total_scanned}, "
                            f"detected={summary.files_detected}, "
                            f"moved={summary.moved_files}, "
                            f"failed={summary.failed_files}"
                        ),
                        "duration_seconds": duration,
                    }
                )
                return

            for rec in summary.records:
                writer.writerow(
                    {
                        "execution_timestamp": summary.execution_timestamp,
                        "mode": mode,
                        "source_root": summary.source,
                        "destination_root": summary.destination,
                        "operation_timestamp": rec.timestamp,
                        "status": rec.status.value,
                        "filename": rec.filename,
                        "destination_name": rec.destination_name or "",
                        "source_path": rec.source_path,
                        "destination_path": rec.destination_path or "",
                        "extension": rec.extension,
                        "size_bytes": rec.size_bytes,
                        "renamed_for_duplicate": rec.renamed_for_duplicate,
                        "reason": rec.reason,
                        "duration_seconds": duration,
                    }
                )
