"""Unit tests for TXT, CSV, and JSON execution report generation."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from file_organizer.config import ExecutionSummary, FileOperationRecord, OperationStatus
from file_organizer.reporter import ReportGenerator, format_summary_text


@pytest.mark.unit
class TestReporter:
    def _sample_summary(self, *, dry_run: bool = False) -> ExecutionSummary:
        return ExecutionSummary(
            execution_timestamp="2026-12-21T14:00:00",
            source="sample_data/input",
            destination="sample_data/output",
            dry_run=dry_run,
            recursive=True,
            extensions=(".jpg", ".jpeg"),
            total_scanned=5,
            files_detected=3,
            moved_files=0 if dry_run else 2,
            would_move_files=2 if dry_run else 0,
            skipped_files=2,
            unrelated_files=1,
            filtered_out_files=1,
            duplicate_conflicts=1,
            total_bytes_moved=0 if dry_run else 4096,
            total_bytes_planned=4096 if dry_run else 0,
            duration_seconds=0.1234,
            records=[
                FileOperationRecord(
                    source_path="photo.jpg",
                    destination_path="photo_1.jpg",
                    filename="photo.jpg",
                    destination_name="photo_1.jpg",
                    extension=".jpg",
                    size_bytes=4096,
                    status=OperationStatus.WOULD_MOVE if dry_run else OperationStatus.MOVED,
                    renamed_for_duplicate=True,
                    reason="Renamed due to duplicate filename",
                    timestamp="2026-12-21T14:00:00",
                ),
            ],
        )

    def test_generates_json_csv_and_txt_reports(self, tmp_path: Path) -> None:
        summary = self._sample_summary()
        generator = ReportGenerator(tmp_path / "reports", formats=("txt", "csv", "json"))
        paths = generator.generate(summary)

        assert set(paths.keys()) == {"txt", "csv", "json"}

        json_data = json.loads(paths["json"].read_text(encoding="utf-8"))
        assert json_data["mode"] == "execute"
        assert json_data["statistics"]["moved_files"] == 2
        assert json_data["statistics"]["duplicate_conflicts"] == 1
        assert len(json_data["operations"]) == 1

        with paths["csv"].open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 1
        assert rows[0]["filename"] == "photo.jpg"
        assert rows[0]["destination_name"] == "photo_1.jpg"
        assert rows[0]["renamed_for_duplicate"] == "True"

        txt_content = paths["txt"].read_text(encoding="utf-8")
        assert "Successfully Moved : 2" in txt_content
        assert "photo.jpg -> photo_1.jpg" in txt_content

    def test_empty_records_still_write_summary_row_in_csv(self, tmp_path: Path) -> None:
        summary = ExecutionSummary(
            execution_timestamp="2026-12-21T14:05:00",
            source="empty_in",
            destination="empty_out",
            dry_run=False,
            recursive=False,
            extensions=(".jpg", ".jpeg"),
        )
        paths = ReportGenerator(tmp_path, formats=("csv",)).generate(summary)
        with paths["csv"].open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 1
        assert rows[0]["status"] == "summary"

    def test_dry_run_summary_text_labels(self) -> None:
        text = format_summary_text(self._sample_summary(dry_run=True))
        assert "DRY-RUN" in text
        assert "Would Move" in text
        assert "Total Data Planned" in text
