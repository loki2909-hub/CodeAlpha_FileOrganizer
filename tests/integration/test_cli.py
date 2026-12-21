"""Integration tests for the Smart File Organizer Pro CLI."""

from __future__ import annotations

import io
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from file_organizer.cli import main as cli_main


@pytest.mark.integration
class TestCLI:
    def test_help_exits_zero(self) -> None:
        out = io.StringIO()
        err = io.StringIO()
        with patch("sys.stdout", out), patch("sys.stderr", err):
            code = cli_main(["--help"], stdout=out, stderr=err)
        assert code == 0
        assert "--source" in out.getvalue()
        assert "--destination" in out.getvalue()
        assert "--dry-run" in out.getvalue()

    def test_normal_execution_and_reports(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path], tmp_path: Path
    ) -> None:
        src, dst = workspace
        make_file(src, "alpha.jpg")
        make_file(src, "ignore.txt", content="stay")
        out, err = io.StringIO(), io.StringIO()

        code = cli_main(
            [
                "--source",
                str(src),
                "--destination",
                str(dst),
                "--log-dir",
                str(tmp_path / "logs"),
                "--report-dir",
                str(tmp_path / "reports"),
            ],
            stdout=out,
            stderr=err,
        )
        assert code == 0
        assert (dst / "alpha.jpg").exists()
        assert (src / "ignore.txt").exists()
        assert "Successfully Moved : 1" in out.getvalue()
        assert "Reports saved:" in out.getvalue()

    def test_dry_run_verbose_progress(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        make_file(src, "preview.JPG")
        out, err = io.StringIO(), io.StringIO()

        code = cli_main(
            [
                "--source",
                str(src),
                "--destination",
                str(dst),
                "--dry-run",
                "--verbose",
                "--no-log-file",
                "--no-report",
            ],
            stdout=out,
            stderr=err,
        )
        assert code == 0
        assert not dst.exists()
        assert (src / "preview.JPG").exists()
        assert "DRY-RUN" in out.getvalue()
        assert "WOULD_MOVE" in out.getvalue()

    def test_invalid_arguments_return_code_2(self, workspace: tuple[Path, Path]) -> None:
        src, dst = workspace
        err = io.StringIO()
        assert cli_main([], stdout=io.StringIO(), stderr=err) == 2

        code_bad_size = cli_main(
            ["--source", str(src), "--destination", str(dst), "--min-size", "not_a_size"],
            stdout=io.StringIO(),
            stderr=err,
        )
        assert code_bad_size == 2

        code_conflict = cli_main(
            ["--source", str(src), "--destination", str(dst), "--verbose", "--quiet"],
            stdout=io.StringIO(),
            stderr=err,
        )
        assert code_conflict == 2

    def test_missing_source_and_same_path_errors(self, tmp_path: Path) -> None:
        err = io.StringIO()
        code_missing = cli_main(
            [
                "--source",
                str(tmp_path / "missing"),
                "--destination",
                str(tmp_path / "dst"),
                "--no-log-file",
                "--no-report",
            ],
            stdout=io.StringIO(),
            stderr=err,
        )
        assert code_missing == 2
        assert "does not exist" in err.getvalue()

        same = tmp_path / "same"
        same.mkdir()
        err2 = io.StringIO()
        code_same = cli_main(
            [
                "--source",
                str(same),
                "--destination",
                str(same),
                "--no-log-file",
                "--no-report",
            ],
            stdout=io.StringIO(),
            stderr=err2,
        )
        assert code_same == 2
        assert "must not be identical" in err2.getvalue()

    def test_keyboard_interrupt_returns_130(self, workspace: tuple[Path, Path]) -> None:
        src, dst = workspace
        err = io.StringIO()
        with patch("file_organizer.cli.FileOrganizer.run", side_effect=KeyboardInterrupt):
            code = cli_main(
                [
                    "--source",
                    str(src),
                    "--destination",
                    str(dst),
                    "--no-log-file",
                    "--no-report",
                ],
                stdout=io.StringIO(),
                stderr=err,
            )
        assert code == 130
        assert "cancelled" in err.getvalue().lower()

    def test_main_py_subprocess_invocation(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        project_root = Path(__file__).resolve().parents[2]
        src, dst = workspace
        make_file(src, "subproc.jpg")

        proc = subprocess.run(
            [
                sys.executable,
                str(project_root / "main.py"),
                "--source",
                str(src),
                "--destination",
                str(dst),
                "--no-log-file",
                "--no-report",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0
        assert (dst / "subproc.jpg").exists()

    def test_version_quiet_empty_source_and_module_invocation(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        make_file(src, "quiet_test.jpg")

        out = io.StringIO()
        with patch("sys.stdout", out):
            assert cli_main(["--version"], stdout=out, stderr=io.StringIO()) == 0
        assert "Smart File Organizer Pro" in out.getvalue()

        err = io.StringIO()
        assert (
            cli_main(
                ["--source", "   ", "--destination", str(dst)],
                stdout=io.StringIO(),
                stderr=err,
            )
            == 2
        )
        assert "must not be empty" in err.getvalue()

        quiet_out = io.StringIO()
        code = cli_main(
            [
                "--source",
                str(src),
                "--destination",
                str(dst),
                "--quiet",
                "--no-log-file",
                "--no-report",
            ],
            stdout=quiet_out,
            stderr=io.StringIO(),
        )
        assert code == 0
        assert quiet_out.getvalue() == ""
        assert (dst / "quiet_test.jpg").exists()

        make_file(src, "mod_test.jpg")
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "file_organizer",
                "--source",
                str(src),
                "--destination",
                str(dst),
                "--no-log-file",
                "--no-report",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0
        assert (dst / "mod_test.jpg").exists()

    def test_partial_failure_returns_exit_code_1(
        self, workspace: tuple[Path, Path], make_file: Callable[..., Path]
    ) -> None:
        src, dst = workspace
        make_file(src, "fail_me.jpg", content=b"LOCK")
        from file_organizer.config import OperationStatus
        from file_organizer.mover import MoveResult

        fake_fail = MoveResult(
            status=OperationStatus.FAILED,
            destination_path=None,
            size_bytes=4,
            reason="Simulated failure",
        )
        with patch("file_organizer.organizer.SafeFileMover.move_file", return_value=fake_fail):
            code = cli_main(
                [
                    "--source",
                    str(src),
                    "--destination",
                    str(dst),
                    "--no-log-file",
                    "--no-report",
                ],
                stdout=io.StringIO(),
                stderr=io.StringIO(),
            )
        assert code == 1
