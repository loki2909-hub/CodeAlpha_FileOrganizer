"""Integration tests for end-to-end FileOrganizer workflows."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

from file_organizer.config import OperationStatus, OrganizerConfig
from file_organizer.organizer import FileOrganizer


@pytest.mark.integration
class TestFileOrganizerIntegration:
    def test_moves_jpg_jpeg_all_cases_and_preserves_unrelated(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path], tmp_path: Path
    ) -> None:
        src, dst = workspace
        make_file(src, "a.jpg", content=b"JPG_LOWER")
        make_file(src, "b.JPG", content=b"JPG_UPPER")
        make_file(src, "c.jpeg", content=b"JPEG_LOWER")
        make_file(src, "d.JPEG", content=b"JPEG_UPPER")
        make_file(src, "notes.txt", content="keep me")
        make_file(src, "logo.png", content=b"PNG")
        make_file(src, "sheet.csv", content="a,b\n1,2\n")
        make_file(src, "nested/skip_non_recursive.jpg", content=b"NESTED")

        cfg = OrganizerConfig(
            source=src,
            destination=dst,
            recursive=False,
            log_dir=tmp_path / "logs",
            report_dir=tmp_path / "reports",
        )
        with FileOrganizer(cfg) as organizer:
            summary = organizer.run()

        assert summary.has_failures is False
        assert summary.total_scanned == 7
        assert summary.files_detected == 4
        assert summary.moved_files == 4
        assert summary.unrelated_files == 3
        assert summary.skipped_files == 3
        assert summary.duplicate_conflicts == 0
        expected_bytes = sum(
            len(b) for b in (b"JPG_LOWER", b"JPG_UPPER", b"JPEG_LOWER", b"JPEG_UPPER")
        )
        assert summary.total_bytes_moved == expected_bytes

        assert sorted(p.name for p in dst.iterdir()) == ["a.jpg", "b.JPG", "c.jpeg", "d.JPEG"]
        assert (src / "notes.txt").exists()
        assert (src / "logo.png").exists()
        assert (src / "sheet.csv").exists()
        assert (src / "nested" / "skip_non_recursive.jpg").exists()

        # Verify generated reports exist on disk and contain accurate counts
        assert set(summary.report_paths.keys()) == {"txt", "csv", "json"}
        json_files = list((tmp_path / "reports").glob("*.json"))
        assert len(json_files) == 1
        json_report = json.loads(json_files[0].read_text(encoding="utf-8"))
        assert json_report["statistics"]["moved_files"] == 4

    def test_recursive_with_duplicates_and_destination_inside_source(
        self, tmp_path: Path, make_file: Callable[..., Path]
    ) -> None:
        src = tmp_path / "photos"
        dst = src / "organized"
        make_file(src, "beach.jpg", content=b"ROOT_BEACH")
        make_file(src, "sub1/beach.jpg", content=b"SUB1_BEACH")
        make_file(src, "sub2/beach.jpg", content=b"SUB2_BEACH")
        make_file(src, "sub2/sunset.jpeg", content=b"SUNSET")
        make_file(dst, "preexisting.jpg", content=b"ALREADY_HERE")

        cfg = OrganizerConfig(
            source=src,
            destination=dst,
            recursive=True,
            log_dir=None,
            generate_reports=False,
        )
        with FileOrganizer(cfg) as organizer:
            summary = organizer.run()

        assert summary.has_failures is False
        assert summary.moved_files == 4
        assert summary.duplicate_conflicts == 2
        assert (dst / "preexisting.jpg").read_bytes() == b"ALREADY_HERE"
        assert (dst / "beach.jpg").read_bytes() == b"ROOT_BEACH"
        assert (dst / "beach_1.jpg").read_bytes() == b"SUB1_BEACH"
        assert (dst / "beach_2.jpg").read_bytes() == b"SUB2_BEACH"
        assert (dst / "sunset.jpeg").read_bytes() == b"SUNSET"

    def test_dry_run_makes_zero_filesystem_changes(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path], tmp_path: Path
    ) -> None:
        src, dst = workspace
        f1 = make_file(src, "photo.jpg", content=b"ONE")
        f2 = make_file(src, "sub/photo.jpg", content=b"TWO")

        cfg = OrganizerConfig(
            source=src,
            destination=dst,
            recursive=True,
            dry_run=True,
            log_dir=None,
            report_dir=tmp_path / "reports",
        )
        with FileOrganizer(cfg) as organizer:
            summary = organizer.run()

        assert summary.dry_run is True
        assert summary.moved_files == 0
        assert summary.would_move_files == 2
        assert summary.duplicate_conflicts == 1
        assert summary.total_bytes_moved == 0
        assert summary.total_bytes_planned == 6
        assert not dst.exists()
        assert f1.exists() and f2.exists()
        assert all(r.status == OperationStatus.WOULD_MOVE for r in summary.records)

    def test_spaces_unicode_and_unusual_filenames(
        self, tmp_path: Path, make_file: Callable[..., Path]
    ) -> None:
        src = tmp_path / "my photos café"
        dst = tmp_path / "sorted images (2026)"
        names = [
            "summer vacation 2026.jpg",
            "café_naïve_résumé.JPG",
            "shot.v1.final (edited) [copy].jpeg",
            "rock&roll-test_01.JPEG",
        ]
        for idx, name in enumerate(names):
            make_file(src, name, content=f"DATA_{idx}".encode())

        cfg = OrganizerConfig(
            source=src,
            destination=dst,
            log_dir=None,
            generate_reports=False,
        )
        with FileOrganizer(cfg) as organizer:
            summary = organizer.run()

        assert summary.has_failures is False
        assert summary.moved_files == len(names)
        assert sorted(p.name for p in dst.iterdir()) == sorted(names)

    def test_size_and_date_filtering_together(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        make_file(src, "tiny.jpg", size_bytes=100, mtime=datetime(2026, 6, 1))
        make_file(src, "old.jpg", size_bytes=2000, mtime=datetime(2025, 1, 1))
        make_file(src, "match.jpg", size_bytes=2000, mtime=datetime(2026, 6, 1))
        make_file(src, "huge.jpg", size_bytes=50000, mtime=datetime(2026, 6, 1))

        cfg = OrganizerConfig(
            source=src,
            destination=dst,
            min_size=1024,
            max_size=10240,
            modified_after=datetime(2026, 1, 1),
            modified_before=datetime(2026, 12, 31, 23, 59, 59),
            log_dir=None,
            generate_reports=False,
        )
        with FileOrganizer(cfg) as organizer:
            summary = organizer.run()

        assert summary.files_detected == 4
        assert summary.moved_files == 1
        assert summary.filtered_out_files == 3
        assert summary.skipped_files == 3
        assert [p.name for p in dst.iterdir()] == ["match.jpg"]

    def test_sample_data_matches_expected_output(self, tmp_path: Path) -> None:
        project_root = Path(__file__).resolve().parents[2]
        sample_in = project_root / "sample_data" / "input"
        expected_out = project_root / "sample_data" / "expected_output"
        if not sample_in.exists() or not expected_out.exists():
            pytest.skip("Sample data directories not present")

        temp_src = tmp_path / "sample_input_copy"
        temp_dst = tmp_path / "sample_output"
        shutil.copytree(sample_in, temp_src)

        cfg = OrganizerConfig(
            source=temp_src,
            destination=temp_dst,
            recursive=False,
            log_dir=None,
            generate_reports=False,
        )
        with FileOrganizer(cfg) as organizer:
            summary = organizer.run()

        assert summary.has_failures is False
        actual_files = {p.name: p.read_bytes() for p in temp_dst.iterdir()}
        expected_files = {p.name: p.read_bytes() for p in expected_out.iterdir()}
        assert actual_files == expected_files
