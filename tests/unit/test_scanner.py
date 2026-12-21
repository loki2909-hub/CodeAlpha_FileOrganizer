"""Unit tests for DirectoryScanner protections and traversal behavior."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from file_organizer.exceptions import InvalidPathError, PermissionDeniedError, SourceNotFoundError
from file_organizer.scanner import DirectoryScanner


@pytest.mark.unit
class TestDirectoryScanner:
    def test_missing_source_raises(self, tmp_path: Path) -> None:
        scanner = DirectoryScanner(tmp_path / "does_not_exist", tmp_path / "dest")
        with pytest.raises(SourceNotFoundError):
            list(scanner.scan())

    def test_source_file_raises_invalid_path(
        self, tmp_path: Path, make_file: Callable[..., Path]
    ) -> None:
        f = make_file(tmp_path, "not_a_dir.jpg")
        scanner = DirectoryScanner(f, tmp_path / "dest")
        with pytest.raises(InvalidPathError):
            list(scanner.scan())

    def test_permission_denied_on_source_root(self, workspace: tuple[Path, Path]) -> None:
        src, dst = workspace
        scanner = DirectoryScanner(src, dst)
        with (
            patch("file_organizer.scanner.os.scandir", side_effect=PermissionError("denied")),
            pytest.raises(PermissionDeniedError),
        ):
            scanner.validate_source()

    def test_non_recursive_ignores_subdirectories(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        make_file(src, "root.jpg")
        make_file(src, "nested/child.jpg")

        scanner = DirectoryScanner(src, dst, recursive=False)
        found = [entry.path.name for entry in scanner.scan()]
        assert found == ["root.jpg"]

    def test_recursive_excludes_destination_inside_source(
        self, tmp_path: Path, make_file: Callable[..., Path]
    ) -> None:
        src = tmp_path / "photos"
        dst = src / "organized"
        make_file(src, "keep.jpg")
        make_file(src, "sub/inner.jpg")
        make_file(dst, "already_moved.jpg")
        make_file(dst, "nested_out/done.jpg")

        scanner = DirectoryScanner(src, dst, recursive=True)
        found = sorted(entry.path.name for entry in scanner.scan())
        assert found == ["inner.jpg", "keep.jpg"]

    def test_empty_source_yields_nothing(self, workspace: tuple[Path, Path]) -> None:
        src, dst = workspace
        scanner = DirectoryScanner(src, dst, recursive=True)
        assert list(scanner.scan()) == []

    def test_symlink_dir_not_followed_by_default(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path], tmp_path: Path
    ) -> None:
        src, dst = workspace
        external = tmp_path / "external"
        make_file(external, "outside.jpg")
        make_file(src, "inside.jpg")

        link_dir = src / "link_to_external"
        try:
            os.symlink(external, link_dir, target_is_directory=True)
        except OSError:
            pytest.skip("OS policy does not allow creating symlinks in this environment")

        scanner = DirectoryScanner(src, dst, recursive=True, follow_symlinks=False)
        found = [entry.path.name for entry in scanner.scan()]
        assert found == ["inside.jpg"]

    def test_symlink_file_reported_as_skipped(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path], tmp_path: Path
    ) -> None:
        src, dst = workspace
        target = make_file(tmp_path, "outside.jpg")
        link_file = src / "linked.jpg"
        try:
            os.symlink(target, link_file)
        except OSError:
            pytest.skip("OS policy does not allow creating symlinks in this environment")

        scanner = DirectoryScanner(src, dst, recursive=False, follow_symlinks=False)
        entries = list(scanner.scan())
        assert len(entries) == 1
        assert entries[0].is_symlink is True

    def test_subdirectory_permission_error_recorded(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        bad_sub = src / "locked"
        bad_sub.mkdir()
        make_file(src, "ok.jpg")

        real_scandir = os.scandir

        def fake_scandir(path: Path | str):  # type: ignore[no-untyped-def]
            if Path(path).resolve() == bad_sub.resolve():
                raise PermissionError("blocked")
            return real_scandir(path)

        scanner = DirectoryScanner(src, dst, recursive=True)
        with patch("file_organizer.scanner.os.scandir", side_effect=fake_scandir):
            found = [e.path.name for e in scanner.scan()]

        assert found == ["ok.jpg"]
        assert len(scanner.scan_errors) == 1
        assert "Permission denied" in scanner.scan_errors[0]
