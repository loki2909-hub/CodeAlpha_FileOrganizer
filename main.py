"""Root entry point for Smart File Organizer Pro.

Allows running the CLI directly via:
    python main.py --source <src> --destination <dst>
"""

from __future__ import annotations

import sys
from pathlib import Path


def _ensure_src_on_path() -> None:
    src_dir = Path(__file__).resolve().parent / "src"
    src_str = str(src_dir)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)


def main() -> int:
    """Launch the Smart File Organizer Pro command-line interface."""
    _ensure_src_on_path()
    from file_organizer.cli import main as cli_main

    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
