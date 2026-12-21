"""Unit tests for SafeFileMover collision, rollback, and error handling."""

from __future__ import annotations

import errno
import os
import shutil
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from file_organizer.config import OperationStatus
from file_organizer.exceptions import DestinationError, PermissionDeniedError
from file_organizer.mover import SafeFileMover


@pytest.mark.unit
class TestSafeFileMover:
    def test_ensure_destination_creates_nested_directory(self, tmp_path: Path) -> None:
        dst = tmp_path / "a" / "b" / "c"
        mover = SafeFileMover(dst)
        mover.ensure_destination()
        assert dst.is_dir()

    def test_ensure_destination_rejects_existing_file(
        self, tmp_path: Path, make_file: Callable[..., Path]
    ) -> None:
        existing_file = make_file(tmp_path, "not_a_dir.txt", content="hello")
        mover = SafeFileMover(existing_file)
        with pytest.raises(DestinationError):
            mover.ensure_destination()

    def test_ensure_destination_permission_error(self, tmp_path: Path) -> None:
        dst = tmp_path / "forbidden"
        mover = SafeFileMover(dst)
        with (
            patch.object(Path, "mkdir", side_effect=PermissionError("no access")),
            pytest.raises(PermissionDeniedError),
        ):
            mover.ensure_destination()

    def test_move_preserves_content_and_metadata(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        payload = b"\xff\xd8\xff\xe0TEST_JPEG_PAYLOAD\xff\xd9"
        img = make_file(src, "photo.JPG", content=payload)
        orig_mtime = img.stat().st_mtime

        mover = SafeFileMover(dst)
        result = mover.move_file(img)

        assert result.status == OperationStatus.MOVED
        assert result.renamed_for_duplicate is False
        assert not img.exists()
        assert result.destination_path is not None
        assert result.destination_path.name == "photo.JPG"
        assert result.destination_path.read_bytes() == payload
        assert abs(result.destination_path.stat().st_mtime - orig_mtime) < 2.0

    def test_duplicate_filenames_never_overwrite(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        dst.mkdir()
        existing = make_file(dst, "img.jpg", content=b"EXISTING")
        dup1 = make_file(src, "a/img.jpg", content=b"FROM_A")
        dup2 = make_file(src, "b/img.jpg", content=b"FROM_B")

        mover = SafeFileMover(dst)
        r1 = mover.move_file(dup1)
        r2 = mover.move_file(dup2)

        assert r1.status == OperationStatus.MOVED and r1.renamed_for_duplicate is True
        assert r2.status == OperationStatus.MOVED and r2.renamed_for_duplicate is True
        assert existing.read_bytes() == b"EXISTING"
        assert (dst / "img_1.jpg").read_bytes() == b"FROM_A"
        assert (dst / "img_2.jpg").read_bytes() == b"FROM_B"

    def test_dry_run_reserves_duplicate_names_without_writing(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        f1 = make_file(src, "a/pic.JPG", content=b"ONE")
        f2 = make_file(src, "b/pic.JPG", content=b"TWO")

        mover = SafeFileMover(dst, dry_run=True)
        r1 = mover.move_file(f1)
        r2 = mover.move_file(f2)

        assert r1.status == OperationStatus.WOULD_MOVE
        assert r1.destination_path is not None and r1.destination_path.name == "pic.JPG"
        assert r2.status == OperationStatus.WOULD_MOVE
        assert r2.destination_path is not None and r2.destination_path.name == "pic_1.JPG"
        assert r2.renamed_for_duplicate is True
        assert not dst.exists()
        assert f1.exists() and f2.exists()

    def test_cross_device_fallback_copy_and_verify(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        img = make_file(src, "cross.jpg", content=b"CROSS_DEVICE_CONTENT_123")
        mover = SafeFileMover(dst)

        with patch(
            "file_organizer.mover.os.link",
            side_effect=OSError(errno.EXDEV, "Invalid cross-device link"),
        ):
            result = mover.move_file(img)

        assert result.status == OperationStatus.MOVED
        assert not img.exists()
        assert (dst / "cross.jpg").read_bytes() == b"CROSS_DEVICE_CONTENT_123"

    def test_insufficient_storage_fails_without_losing_source(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        img = make_file(src, "big.jpg", size_bytes=2048)
        mover = SafeFileMover(dst)

        fake_usage = shutil._ntuple_diskusage(total=10000, used=9500, free=500)
        with (
            patch(
                "file_organizer.mover.os.link",
                side_effect=OSError(errno.EXDEV, "cross-device"),
            ),
            patch("file_organizer.mover.shutil.disk_usage", return_value=fake_usage),
        ):
            result = mover.move_file(img)

        assert result.status == OperationStatus.FAILED
        assert "Insufficient storage" in result.reason
        assert img.exists()
        assert not (dst / "big.jpg").exists()

    def test_locked_source_rolls_back_hardlink(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        img = make_file(src, "locked.jpg", content=b"KEEP_ME")
        mover = SafeFileMover(dst)

        real_unlink = Path.unlink

        def fake_unlink(self: Path, missing_ok: bool = False) -> None:
            if self.resolve() == img.resolve():
                raise PermissionError("file is locked by another process")
            real_unlink(self, missing_ok=missing_ok)

        with patch.object(Path, "unlink", fake_unlink):
            result = mover.move_file(img)

        assert result.status == OperationStatus.FAILED
        assert "locked" in result.reason.lower() or "permission" in result.reason.lower()
        assert img.exists() and img.read_bytes() == b"KEEP_ME"
        assert not (dst / "locked.jpg").exists()

    def test_file_disappears_before_move(self, workspace: tuple[Path, Path]) -> None:
        src, dst = workspace
        ghost = src / "vanished.jpg"
        mover = SafeFileMover(dst)
        result = mover.move_file(ghost)
        assert result.status == OperationStatus.FAILED
        assert "disappeared" in result.reason.lower()

    def test_race_condition_file_exists_retries_with_suffix(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        img = make_file(src, "race.jpg", content=b"WINNER")
        mover = SafeFileMover(dst)

        real_link = os.link
        calls = {"count": 0}

        def flaky_link(s: Path | str, d: Path | str) -> None:
            calls["count"] += 1
            if calls["count"] == 1:
                raise FileExistsError("claimed concurrently")
            real_link(s, d)

        with patch("file_organizer.mover.os.link", side_effect=flaky_link):
            result = mover.move_file(img)

        assert result.status == OperationStatus.MOVED
        assert result.renamed_for_duplicate is True
        assert result.destination_path is not None
        assert result.destination_path.name == "race_1.jpg"

    def test_copy_fallback_enospc_rolls_back(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        img = make_file(src, "diskfull.jpg", content=b"DATA")
        mover = SafeFileMover(dst)

        with (
            patch(
                "file_organizer.mover.os.link",
                side_effect=OSError(errno.EXDEV, "cross-device"),
            ),
            patch(
                "file_organizer.mover.shutil.copyfileobj",
                side_effect=OSError(errno.ENOSPC, "No space left on device"),
            ),
        ):
            result = mover.move_file(img)

        assert result.status == OperationStatus.FAILED
        assert "Insufficient storage" in result.reason
        assert img.exists()
        assert not (dst / "diskfull.jpg").exists()

    def test_copy_fallback_size_mismatch_rolls_back(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        img = make_file(src, "mismatch.jpg", content=b"ABCDEF")
        mover = SafeFileMover(dst)

        with (
            patch(
                "file_organizer.mover.os.link",
                side_effect=OSError(errno.EXDEV, "cross-device"),
            ),
            patch("file_organizer.mover.shutil.copyfileobj", return_value=None),
        ):
            result = mover.move_file(img)

        assert result.status == OperationStatus.FAILED
        assert "Size mismatch" in result.reason
        assert img.exists()
        assert not (dst / "mismatch.jpg").exists()

    def test_unexpected_os_error_reported_cleanly(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        img = make_file(src, "ioerr.jpg", content=b"IO")
        mover = SafeFileMover(dst)

        with patch(
            "file_organizer.mover.os.link",
            side_effect=OSError(errno.EIO, "Input/output error"),
        ):
            result = mover.move_file(img)

        assert result.status == OperationStatus.FAILED
        assert "Unexpected filesystem error" in result.reason
        assert img.exists()
