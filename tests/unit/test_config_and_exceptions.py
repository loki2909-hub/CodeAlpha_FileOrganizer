"""Unit tests for configuration validation, parsers, and custom exceptions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from file_organizer.config import (
    DEFAULT_EXTENSIONS,
    OrganizerConfig,
    format_bytes,
    is_same_or_descendant,
    normalize_extensions,
    normalize_report_formats,
    parse_date_filter,
    parse_size_bytes,
    redact_home_path,
)
from file_organizer.exceptions import (
    ConfigurationError,
    DestinationError,
    FileMoveError,
    FileOrganizerError,
    InsufficientStorageError,
    InvalidPathError,
    PathSafetyError,
    PermissionDeniedError,
    SourceNotFoundError,
)


@pytest.mark.unit
class TestExceptions:
    def test_exit_codes_and_hierarchy(self) -> None:
        assert issubclass(ConfigurationError, FileOrganizerError)
        assert issubclass(SourceNotFoundError, InvalidPathError)
        assert issubclass(PathSafetyError, InvalidPathError)
        assert issubclass(PermissionDeniedError, FileOrganizerError)
        assert issubclass(DestinationError, FileOrganizerError)
        assert issubclass(InsufficientStorageError, FileOrganizerError)
        assert issubclass(FileMoveError, FileOrganizerError)

        assert ConfigurationError.exit_code == 2
        assert SourceNotFoundError.exit_code == 2
        assert PathSafetyError.exit_code == 2
        assert DestinationError.exit_code == 3
        assert PermissionDeniedError.exit_code == 3
        assert FileMoveError.exit_code == 1


@pytest.mark.unit
class TestParsers:
    def test_normalize_extensions_deduplicates_and_lowercases(self) -> None:
        assert normalize_extensions(["JPG", ".jpg", " JPEG ", ".Png"]) == (
            ".jpg",
            ".jpeg",
            ".png",
        )

    @pytest.mark.parametrize("bad_exts", [[], [""], ["."], ["jpg/png"], ["a\\b"], ["a\x00b"]])
    def test_normalize_extensions_rejects_invalid(self, bad_exts: list[str]) -> None:
        with pytest.raises(ConfigurationError):
            normalize_extensions(bad_exts)

    def test_normalize_report_formats(self) -> None:
        assert normalize_report_formats(["JSON", "csv", "json", "TXT"]) == ("json", "csv", "txt")
        with pytest.raises(ConfigurationError):
            normalize_report_formats(["xml"])

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("0", 0),
            ("512", 512),
            ("512B", 512),
            ("1KB", 1024),
            ("2.5kb", 2560),
            ("1M", 1024**2),
            ("2MB", 2 * 1024**2),
            ("1GB", 1024**3),
        ],
    )
    def test_parse_size_bytes_valid(self, text: str, expected: int) -> None:
        assert parse_size_bytes(text) == expected

    @pytest.mark.parametrize("bad", ["", "-10", "abc", "10XB", "MB"])
    def test_parse_size_bytes_invalid(self, bad: str) -> None:
        with pytest.raises(ConfigurationError):
            parse_size_bytes(bad)

    def test_parse_date_filter(self) -> None:
        start = parse_date_filter("2026-03-15", end_of_day=False)
        end = parse_date_filter("2026-03-15", end_of_day=True)
        iso = parse_date_filter("2026-03-15T10:30:00")
        aware = parse_date_filter("2026-03-15T10:30:00+00:00")

        assert start == datetime(2026, 3, 15, 0, 0, 0)
        assert end == datetime(2026, 3, 15, 23, 59, 59, 999999)
        assert iso == datetime(2026, 3, 15, 10, 30, 0)
        assert aware.tzinfo is None

    @pytest.mark.parametrize("bad", ["", "   ", "not-a-date", "2026-13-45"])
    def test_parse_date_filter_invalid(self, bad: str) -> None:
        with pytest.raises(ConfigurationError):
            parse_date_filter(bad)

    def test_format_bytes(self) -> None:
        assert format_bytes(0) == "0 B"
        assert format_bytes(999) == "999 B"
        assert format_bytes(1024) == "1.00 KB"
        assert format_bytes(1024**2) == "1.00 MB"
        assert format_bytes(1024**3) == "1.00 GB"
        assert format_bytes(2 * 1024**4) == "2.00 TB"

    def test_redact_home_path(self) -> None:
        home = Path.home().resolve()
        assert redact_home_path(home) == "~"
        assert redact_home_path(home / "Pictures" / "a.jpg") == "~/Pictures/a.jpg"
        other = (
            Path("/nonexistent_other_root/photos")
            if Path("/").anchor == "/"
            else Path("Z:\\other\\photos")
        )
        assert redact_home_path(other) == str(other)

    def test_is_same_or_descendant(self, tmp_path: Path) -> None:
        parent = (tmp_path / "photos").resolve()
        child = (parent / "organized" / "2026").resolve()
        sibling = (tmp_path / "photos_backup").resolve()

        assert is_same_or_descendant(parent, parent) is True
        assert is_same_or_descendant(child, parent) is True
        assert is_same_or_descendant(sibling, parent) is False


@pytest.mark.unit
class TestOrganizerConfig:
    def test_defaults_and_destination_inside_source(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        dst = src / "sorted"
        cfg = OrganizerConfig(source=src, destination=dst)

        assert cfg.extensions == DEFAULT_EXTENSIONS
        assert cfg.destination_inside_source is True
        assert cfg.generate_reports is True

    def test_identical_source_and_destination_rejected(self, tmp_path: Path) -> None:
        folder = tmp_path / "same"
        with pytest.raises(PathSafetyError):
            OrganizerConfig(source=folder, destination=folder)

    def test_invalid_paths_and_ranges_rejected(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        dst = tmp_path / "dst"

        with pytest.raises(InvalidPathError):
            OrganizerConfig(source=Path("   "), destination=dst)
        with pytest.raises(InvalidPathError):
            OrganizerConfig(source=src, destination=Path(" "))
        with pytest.raises(InvalidPathError):
            OrganizerConfig(source=Path("bad\x00path"), destination=dst)
        with pytest.raises(ConfigurationError):
            OrganizerConfig(source=src, destination=dst, min_size=-1)
        with pytest.raises(ConfigurationError):
            OrganizerConfig(source=src, destination=dst, max_size=-5)
        with pytest.raises(ConfigurationError):
            OrganizerConfig(source=src, destination=dst, min_size=100, max_size=50)
        with pytest.raises(ConfigurationError):
            OrganizerConfig(
                source=src,
                destination=dst,
                modified_after=datetime(2026, 6, 1),
                modified_before=datetime(2026, 5, 1),
            )

    def test_no_report_clears_formats(self, tmp_path: Path) -> None:
        cfg = OrganizerConfig(
            source=tmp_path / "s",
            destination=tmp_path / "d",
            generate_reports=False,
            report_formats=("invalid",),
        )
        assert cfg.report_formats == ()
