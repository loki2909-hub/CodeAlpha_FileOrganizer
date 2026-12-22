"""Local web server entry point for Smart File Organizer Pro.

Start locally with:
    python web_app.py

Runs at http://127.0.0.1:5000 by default.
Admin creation (never hardcoded):
    flask --app web_app create-admin
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")

from web import create_app  # noqa: E402

app = create_app()


if __name__ == "__main__":
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "true").strip().lower() in {"1", "true", "yes"}
    app.run(host=host, port=port, debug=debug)
