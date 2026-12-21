"""Unit tests for logging configuration and color/privacy formatters."""

from __future__ import annotations

import io
import logging
from pathlib import Path

import pytest

from file_organizer.logger import (
    ColorConsoleFormatter,
    PrivacyFileFormatter,
    close_logger_handlers,
    configure_logging,
    supports_color,
)


@pytest.mark.unit
class TestLogger:
    def test_supports_color_respects_env_and_tty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        stream = io.StringIO()
        monkeypatch.delenv("NO_COLOR", raising=False)
        monkeypatch.delenv("FORCE_COLOR", raising=False)
        assert supports_color(stream) is False

        monkeypatch.setenv("FORCE_COLOR", "1")
        assert supports_color(stream) is True

        monkeypatch.setenv("NO_COLOR", "1")
        assert supports_color(stream) is False

    def test_color_formatter_adds_ansi_only_when_enabled(self) -> None:
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello",
            args=(),
            exc_info=None,
        )
        plain = ColorConsoleFormatter(use_color=False).format(record)
        colored = ColorConsoleFormatter(use_color=True).format(record)
        assert "\033[" not in plain
        assert "\033[32m" in colored and colored.endswith("\033[0m")

    def test_privacy_formatter_redacts_home(self) -> None:
        home = str(Path.home().resolve())
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Moved file from %s/photos/a.jpg",
            args=(home,),
            exc_info=None,
        )
        formatted = PrivacyFileFormatter().format(record)
        assert home not in formatted
        assert "~" in formatted

    def test_configure_logging_writes_rotating_log_file(self, tmp_path: Path) -> None:
        log_dir = tmp_path / "logs"
        buffer = io.StringIO()
        logger, log_path = configure_logging(
            verbose=True,
            log_dir=log_dir,
            console_stream=buffer,
        )
        try:
            logger.info("Sample log entry")
            assert log_path is not None and log_path.exists()
            assert "Sample log entry" in buffer.getvalue()
        finally:
            close_logger_handlers(logger)

        content = log_path.read_text(encoding="utf-8")
        assert "Sample log entry" in content

    def test_configure_logging_quiet_and_mkdir_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        buffer = io.StringIO()
        logger, log_path = configure_logging(
            quiet=True,
            log_dir=tmp_path / "blocked",
            console_stream=buffer,
        )
        try:
            logger.info("hidden info")
            assert "hidden info" not in buffer.getvalue()
            assert log_path is not None
        finally:
            close_logger_handlers(logger)

        def boom(*args: object, **kwargs: object) -> None:
            raise OSError("cannot create log dir")

        monkeypatch.setattr(Path, "mkdir", boom)
        warn_buf = io.StringIO()
        logger2, log_path2 = configure_logging(
            log_dir=tmp_path / "nope",
            console_stream=warn_buf,
        )
        try:
            assert log_path2 is None
        finally:
            close_logger_handlers(logger2)
