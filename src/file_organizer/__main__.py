"""Support invoking the package via ``python -m file_organizer``."""

from __future__ import annotations

from file_organizer.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
