"""Structured console and rotating file logging with optional ANSI colors."""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Final, TextIO

from file_organizer.config import DEFAULT_LOG_FILE, redact_home_path

MAX_LOG_BYTES: Final[int] = 5 * 1024 * 1024  # 5 MiB
BACKUP_COUNT: Final[int] = 5
LOGGER_NAME: Final[str] = "file_organizer"

_COLORS: Final[dict[int, str]] = {
    logging.DEBUG: "\033[36m",     # Cyan
    logging.INFO: "\033[32m",      # Green
    logging.WARNING: "\033[33m",   # Yellow
    logging.ERROR: "\033[31m",     # Red
    logging.CRITICAL: "\033[1;31m",  # Bold Red
}
_RESET: Final[str] = "\033[0m"


def supports_color(stream: TextIO | None = None) -> bool:
    """Return True if the target output stream safely supports ANSI colors."""
    target = stream if stream is not None else sys.stdout
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    isatty = getattr(target, "isatty", None)
    if not callable(isatty) or not isatty():
        return False
    if os.name == "nt":
        return bool(
            os.environ.get("WT_SESSION")
            or os.environ.get("ANSICON")
            or os.environ.get("TERM")
            or os.environ.get("TERM_PROGRAM")
            or os.environ.get("VSCODE_PID")
        )
    return True


class ColorConsoleFormatter(logging.Formatter):
    """Formats console log lines with optional ANSI level coloring."""

    def __init__(self, *, use_color: bool = False) -> None:
        super().__init__(fmt="%(levelname)-7s | %(message)s")
        self.use_color = use_color

    def format(self, record: logging.LogRecord) -> str:
        formatted = super().format(record)
        if not self.use_color:
            return formatted
        color = _COLORS.get(record.levelno, "")
        if not color:
            return formatted
        return f"{color}{formatted}{_RESET}"


class PrivacyFileFormatter(logging.Formatter):
    """Structured timestamped formatter for persistent rotating log files."""

    def __init__(self) -> None:
        super().__init__(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    def format(self, record: logging.LogRecord) -> str:
        message = super().format(record)
        try:
            home = str(Path.home().resolve())
            if home in message:
                message = message.replace(home, "~")
        except RuntimeError:
            pass
        return message


def configure_logging(
    *,
    verbose: bool = False,
    quiet: bool = False,
    log_dir: Path | None = None,
    log_filename: str = DEFAULT_LOG_FILE,
    console_stream: TextIO | None = None,
) -> tuple[logging.Logger, Path | None]:
    """Configure console and rotating file handlers for the organizer logger.

    Returns:
        A tuple of ``(logger, active_log_file_path_or_none)``.
    """
    logger = logging.getLogger(LOGGER_NAME)
    close_logger_handlers(logger)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    stream = console_stream if console_stream is not None else sys.stdout
    console_handler = logging.StreamHandler(stream)
    if quiet:
        console_handler.setLevel(logging.ERROR)
    elif verbose:
        console_handler.setLevel(logging.DEBUG)
    else:
        console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(ColorConsoleFormatter(use_color=supports_color(stream)))
    logger.addHandler(console_handler)

    log_path: Path | None = None
    if log_dir is not None:
        try:
            resolved_dir = log_dir.expanduser().resolve(strict=False)
            resolved_dir.mkdir(parents=True, exist_ok=True)
            log_path = resolved_dir / log_filename
            file_handler = RotatingFileHandler(
                filename=log_path,
                maxBytes=MAX_LOG_BYTES,
                backupCount=BACKUP_COUNT,
                encoding="utf-8",
            )
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(PrivacyFileFormatter())
            logger.addHandler(file_handler)
            logger.debug("Log file initialized at %s", redact_home_path(log_path))
        except OSError as exc:
            logger.warning(
                "Could not initialize rotating log file in %s: %s",
                redact_home_path(log_dir),
                exc,
            )
            log_path = None

    return logger, log_path


def close_logger_handlers(logger: logging.Logger) -> None:
    """Flush, close, and detach all handlers attached to ``logger``."""
    for handler in list(logger.handlers):
        try:
            handler.flush()
            handler.close()
        finally:
            logger.removeHandler(handler)
