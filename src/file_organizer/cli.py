"""Command-line interface for Smart File Organizer Pro."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from file_organizer.config import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_EXTENSIONS,
    DEFAULT_LOG_DIR,
    DEFAULT_REPORT_DIR,
    DEFAULT_REPORT_FORMATS,
    OperationStatus,
    OrganizerConfig,
    parse_date_filter,
    parse_size_bytes,
)
from file_organizer.exceptions import ConfigurationError, FileOrganizerError
from file_organizer.logger import supports_color
from file_organizer.organizer import FileOrganizer, ProgressCallback
from file_organizer.reporter import format_summary_text

BANNER = rf"""
+--------------------------------------------------------------+
|          {APP_NAME}  v{APP_VERSION}                  |
|      Safe, Automated JPG/JPEG File Organization Utility      |
+--------------------------------------------------------------+
""".strip("\n")


def _colorize(text: str, code: str, stream: TextIO) -> str:
    if not supports_color(stream):
        return text
    return f"\033[{code}m{text}\033[0m"


def build_parser() -> argparse.ArgumentParser:
    """Create and return the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="file-organizer",
        description=(
            f"{APP_NAME}: Safely scan a source directory and move JPG/JPEG "
            "files (or custom extensions) into a destination directory."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            '  python main.py --source "sample_data/input" --destination "sample_data/output"\n'
            '  python main.py --source "photos" --destination "organized" --dry-run\n'
            '  python main.py --source "photos" --destination "organized" --recursive --verbose\n'
            '  python main.py --source "photos" --destination "large_jpgs" --min-size 100KB '
            "--after 2026-01-01\n"
        ),
    )

    parser.add_argument(
        "-s",
        "--source",
        required=True,
        help="Source directory to scan for image files.",
    )
    parser.add_argument(
        "-d",
        "--destination",
        required=True,
        help="Destination directory where matching files will be moved.",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="Scan nested subdirectories inside the source folder.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview planned moves without creating folders or modifying files.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable detailed debug logging output.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress banner and informational console messages.",
    )
    parser.add_argument(
        "--extensions",
        nargs="+",
        default=list(DEFAULT_EXTENSIONS),
        metavar="EXT",
        help="File extensions to move (default: .jpg .jpeg).",
    )
    parser.add_argument(
        "--min-size",
        type=str,
        default=None,
        help="Minimum file size filter (e.g. 500, 10KB, 2MB).",
    )
    parser.add_argument(
        "--max-size",
        type=str,
        default=None,
        help="Maximum file size filter (e.g. 5MB, 100MB).",
    )
    parser.add_argument(
        "--after",
        type=str,
        default=None,
        help="Only move files modified on or after this date (YYYY-MM-DD or ISO-8601).",
    )
    parser.add_argument(
        "--before",
        type=str,
        default=None,
        help="Only move files modified on or before this date (YYYY-MM-DD or ISO-8601).",
    )
    parser.add_argument(
        "--follow-symlinks",
        action="store_true",
        help="Allow following symbolic links (protected against cycles).",
    )
    parser.add_argument(
        "--log-dir",
        type=str,
        default=str(DEFAULT_LOG_DIR),
        help="Directory for rotating log files (default: logs).",
    )
    parser.add_argument(
        "--no-log-file",
        action="store_true",
        help="Disable writing rotating log files to disk.",
    )
    parser.add_argument(
        "--report-dir",
        type=str,
        default=str(DEFAULT_REPORT_DIR),
        help="Directory for generated execution reports (default: reports).",
    )
    parser.add_argument(
        "--report-formats",
        nargs="+",
        default=list(DEFAULT_REPORT_FORMATS),
        metavar="FMT",
        help="Report formats to generate: txt csv json (default: txt csv json).",
    )
    parser.add_argument(
        "--no-report",
        action="store_true",
        help="Skip generating TXT/CSV/JSON report files.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {APP_VERSION}",
    )
    return parser


def build_config_from_args(args: argparse.Namespace) -> OrganizerConfig:
    """Convert parsed CLI arguments into a validated ``OrganizerConfig``."""
    if not str(args.source).strip() or not str(args.destination).strip():
        raise ConfigurationError("Source and destination paths must not be empty.")

    if args.verbose and args.quiet:
        raise ConfigurationError("Cannot combine --verbose and --quiet.")

    min_size = parse_size_bytes(args.min_size) if args.min_size is not None else None
    max_size = parse_size_bytes(args.max_size) if args.max_size is not None else None
    modified_after = parse_date_filter(args.after, end_of_day=False) if args.after else None
    modified_before = parse_date_filter(args.before, end_of_day=True) if args.before else None

    return OrganizerConfig(
        source=Path(args.source),
        destination=Path(args.destination),
        extensions=tuple(args.extensions),
        recursive=bool(args.recursive),
        dry_run=bool(args.dry_run),
        verbose=bool(args.verbose),
        quiet=bool(args.quiet),
        min_size=min_size,
        max_size=max_size,
        modified_after=modified_after,
        modified_before=modified_before,
        follow_symlinks=bool(args.follow_symlinks),
        log_dir=None if args.no_log_file else Path(args.log_dir),
        report_dir=None if args.no_report else Path(args.report_dir),
        report_formats=tuple(args.report_formats),
        generate_reports=not bool(args.no_report),
    )


def _make_progress_printer(stream: TextIO) -> ProgressCallback:
    def _on_progress(index: int, path: Path, status: OperationStatus) -> None:
        stream.write(f"  [{index}] {status.value.upper():<10} {path.name}\n")
        stream.flush()

    return _on_progress


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run the Smart File Organizer Pro CLI and return an exit status code."""
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    parser = build_parser()

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 1

    try:
        config = build_config_from_args(args)
    except FileOrganizerError as exc:
        err.write(_colorize(f"Error: {exc}\n", "31", err))
        return exc.exit_code

    if not config.quiet:
        out.write(_colorize(f"{BANNER}\n\n", "36", out))
        out.flush()

    progress_cb: ProgressCallback | None = None
    if config.verbose and not config.quiet:
        progress_cb = _make_progress_printer(out)

    try:
        with FileOrganizer(config, progress_callback=progress_cb) as organizer:
            summary = organizer.run()
    except FileOrganizerError as exc:
        err.write(_colorize(f"Error: {exc}\n", "31", err))
        return exc.exit_code
    except KeyboardInterrupt:
        err.write(_colorize("\nOperation cancelled by user.\n", "33", err))
        return 130
    except OSError as exc:
        err.write(_colorize(f"Unexpected filesystem error: {exc}\n", "31", err))
        return 1

    if not config.quiet:
        out.write("\n" + format_summary_text(summary) + "\n")
        if summary.report_paths:
            out.write("Reports saved:\n")
            for fmt, report_path in summary.report_paths.items():
                out.write(f"  - {fmt.upper():<4}: {report_path}\n")
        out.flush()

    if summary.has_failures:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
