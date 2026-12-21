"""Unit tests for file extension, size, and date filters."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

from file_organizer.filters import FileFilter


@pytest.mark.unit
class TestFileFilter:
    @pytest.mark.parametrize(
        ("filename", "expected"),
        [
            ("photo.jpg", True),
            ("photo.JPG", True),
            ("photo.jpeg", True),
            ("photo.JPEG", True),
            ("photo.JpG", True),
            ("vector.png", False),
            ("notes.txt", False),
            ("no_extension", False),
            ("archive.jpg.bak", False),
        ],
    )
    def test_default_extension_matching(self, filename: str, expected: bool) -> None:
        file_filter = FileFilter()
        assert file_filter.matches_extension(Path(filename)) is expected

    def test_size_filters_inclusive_bounds(
        self, tmp_path: Path, make_file: Callable[..., Path]
    ) -> None:
        small = make_file(tmp_path, "small.jpg", size_bytes=50)
        exact_min = make_file(tmp_path, "exact_min.jpg", size_bytes=100)
        exact_max = make_file(tmp_path, "exact_max.jpg", size_bytes=500)
        large = make_file(tmp_path, "large.jpg", size_bytes=501)

        flt = FileFilter(min_size=100, max_size=500)
        assert flt.evaluate(small, small.stat()).accepted is False
        assert flt.evaluate(small, small.stat()).matched_extension is True
        assert flt.evaluate(exact_min, exact_min.stat()).accepted is True
        assert flt.evaluate(exact_max, exact_max.stat()).accepted is True
        assert flt.evaluate(large, large.stat()).accepted is False
        assert "exceeds maximum" in flt.evaluate(large, large.stat()).reason

    def test_date_filters(self, tmp_path: Path, make_file: Callable[..., Path]) -> None:
        old_file = make_file(tmp_path, "old.jpg", mtime=datetime(2025, 12, 31, 23, 59, 0))
        mid_file = make_file(tmp_path, "mid.jpg", mtime=datetime(2026, 6, 15, 12, 0, 0))
        new_file = make_file(tmp_path, "new.jpg", mtime=datetime(2026, 12, 20, 9, 0, 0))

        flt = FileFilter(
            modified_after=datetime(2026, 1, 1, 0, 0, 0),
            modified_before=datetime(2026, 12, 1, 23, 59, 59),
        )
        res_old = flt.evaluate(old_file, old_file.stat())
        res_mid = flt.evaluate(mid_file, mid_file.stat())
        res_new = flt.evaluate(new_file, new_file.stat())

        assert res_old.accepted is False and "is before" in res_old.reason
        assert res_mid.accepted is True
        assert res_new.accepted is False and "is after" in res_new.reason

    def test_unrelated_extension_rejected_before_size_or_date(
        self, tmp_path: Path, make_file: Callable[..., Path]
    ) -> None:
        txt = make_file(tmp_path, "readme.txt", size_bytes=10)
        flt = FileFilter(min_size=1000)
        result = flt.evaluate(txt, txt.stat())
        assert result.matched_extension is False
        assert result.accepted is False

    def test_custom_extensions(self, tmp_path: Path, make_file: Callable[..., Path]) -> None:
        png = make_file(tmp_path, "icon.PNG")
        jpg = make_file(tmp_path, "photo.jpg")
        flt = FileFilter(extensions=("png", ".webp"))
        assert flt.evaluate(png, png.stat()).accepted is True
        assert flt.evaluate(jpg, jpg.stat()).accepted is False
