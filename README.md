# Smart File Organizer Pro (CLI + Full-Stack Web App)

> **CodeAlpha Python Programming Internship — Task 3: Task Automation with Python Scripts**  
> **Official Core Requirement:** Move all `.jpg` files from a source folder to a new destination folder.

![Python](https://img.shields.io/badge/Python-3.11%2B%20(Tested%203.14.6)-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Web%20Stack-Flask%203.1%20%2B%20SQLAlchemy%202.1-000000?logo=flask&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-122%20Passed%20(93%20CLI%20%2B%2029%20Web)-brightgreen)
![Coverage](https://img.shields.io/badge/Line%20%7C%20Branch%20Coverage-87.43%25%20%7C%2071.02%25-blue)

**Smart File Organizer Pro** combines:
1. A **standard-library-only Python CLI automation utility** (`main.py` / `src/file_organizer/`) that safely detects and organizes `.jpg`/`.jpeg` files.
2. A **full-stack Flask web application** (`web_app.py` / `web/`) with a dark glassmorphic dashboard UI, separate **User Login** and **Admin Login** portals, isolated per-user workspaces, safe drag-and-drop multi-file & ZIP uploads, live dry-run preview, ZIP & TXT/CSV/JSON report downloads, SQLite + Alembic migrations, real Chart.js analytics, and admin audit logging.

The web app **reuses the existing CLI `FileOrganizer` engine directly** — zero duplication of file movement logic.

---

## Key Features

### CLI Engine (Stdlib Only)
- Case-insensitive `.jpg`/`.jpeg` detection (+ optional `--extensions`)
- Atomic hard-link move + cross-device `O_EXCL` copy fallback, disk-space check, metadata preservation, and rollback
- Collision-safe duplicate renaming (`sunset_beach_1.jpg`) — never overwrites
- Dry-run preview, recursive scanning (excludes nested destination trees), symlink/cycle protection
- Size & date filters (`--min-size`, `--max-size`, `--after`, `--before`)
- Rotating logs (`logs/file_organizer.log`) and TXT/CSV/JSON reports with `~` home-path redaction

### Full-Stack Web Application
- **Dual Portals (Strict Role Separation):**
  - User Portal (`/auth/register`, `/auth/login`, `/dashboard`, `/organizer`, `/profile`)
  - Admin Portal (`/admin/login`, `/admin/dashboard`, `/admin/users`, `/admin/jobs`, `/admin/audit-logs`, `/admin/settings`)
- **Security Hardening:**
  - `Flask-WTF` CSRF protection globally (forms + AJAX `X-CSRFToken`)
  - `Werkzeug` scrypt password hashing + per-account lockout after 5 failed attempts
  - Single-use SHA-256-hashed password reset tokens
  - Server-side `@user_required` and `@admin_required` authorization + cross-user isolation (`403`)
  - Zero server path exposure — isolated per-user/per-job workspaces under `instance/workspaces/`
  - Safe ZIP extraction (blocks `..` / backslash traversal, symlinks, encrypted/nested ZIPs, and compression-ratio ZIP bombs)
  - Security headers (`CSP`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`)
  - Custom error pages (`400`, `401`, `403`, `404`, `413`, `500`) with zero stack-trace leakage
- **Premium Dark UI:** Deep obsidian/navy glassmorphic theme, responsive sidebar (Bootstrap 5 + Lucide icons), Chart.js analytics, drag-and-drop multi-file uploader with live progress bar, confirmation modals, and toast notifications.

---

## Project Structure

```text
CodeAlpha_FileOrganizer/
├── src/file_organizer/          # Existing stdlib-only CLI engine (preserved intact)
│   ├── cli.py, config.py, exceptions.py, filters.py
│   ├── logger.py, mover.py, organizer.py, reporter.py, scanner.py
│   └── __init__.py, __main__.py
├── web/                         # Full-stack Flask web application
│   ├── __init__.py              # Application factory, error handlers, headers, CLI cmds
│   ├── config.py                # Env-driven Dev/Prod/Testing configs
│   ├── extensions.py            # SQLAlchemy, LoginManager, CSRF, Migrate + SQLite FKs
│   ├── decorators.py            # @user_required, @admin_required
│   ├── forms.py                 # WTForms with CSRF & validation
│   ├── models/                  # SQLAlchemy 2.x ORM models (users, jobs, files, audits, settings)
│   ├── routes/                  # main, auth, dashboard, organizer, profile, admin blueprints
│   ├── services/                # auth, upload, organization (CLI bridge), report, analytics, settings
│   ├── templates/               # base, landing, auth, user, admin, components, errors
│   └── static/                  # css/app.css, js/app.js
├── migrations/                  # Alembic / Flask-Migrate schema revisions
├── tests/
│   ├── conftest.py
│   ├── unit/                    # CLI unit tests (preserved)
│   ├── integration/             # CLI integration tests (preserved)
│   └── web/                     # Auth, dashboard, organizer, admin & security tests
├── sample_data/                 # input/ (11 files) & expected_output/ (5 files)
├── docs/                        # ARCHITECTURE, PROJECT_REPORT, TESTING_REPORT, USER_GUIDE, INTERNSHIP_DELIVERABLES
├── logs/.gitkeep
├── reports/.gitkeep
├── main.py                      # CLI entry point (`python main.py --help`)
├── web_app.py                   # Web server entry point (`python web_app.py`)
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
└── .gitignore
```

---

## Windows 11 Setup & Installation

```powershell
# 1. Navigate to the project
cd D:\CodeAlpha\CodeAlpha_FileOrganizer

# 2. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies (dev includes pytest, ruff, mypy, plus web deps)
pip install -r requirements-dev.txt
pip install --no-deps -e .
```

### Environment Variables (Optional)

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | Random key persisted to `instance/.secret_key` | Flask session/CSRF signing key |
| `DATABASE_URL` | `sqlite:///instance/file_organizer.db` | SQLAlchemy database URI |
| `FLASK_HOST` | `127.0.0.1` | Bind address |
| `FLASK_PORT` | `5000` | Port (change if 5000 is occupied locally) |
| `FLASK_DEBUG` | `true` | Debug mode (`false` in production) |
| `SESSION_COOKIE_SECURE` | `false` | Set `true` behind HTTPS |
| `SKIP_AUTO_CREATE_DB` | *(unset)* | Set `1` when running `flask db upgrade` on clean DBs |
| `ALLOW_DEV_RESET_PREVIEW` | `false` | Local-only reset-link preview when SMTP is unset |
| `MAIL_SERVER` / `MAIL_PORT` / `MAIL_USERNAME` / `MAIL_PASSWORD` | *(unset)* | Optional SMTP for password reset emails |
| `ADMIN_FULL_NAME` / `ADMIN_USERNAME` / `ADMIN_EMAIL` / `ADMIN_PASSWORD` | *(unset)* | Non-interactive admin creation |

### Database Initialization & Migrations

```powershell
# Clean database using Alembic migrations (recommended)
$env:SKIP_AUTO_CREATE_DB = "1"
flask --app web_app db upgrade
Remove-Item Env:SKIP_AUTO_CREATE_DB
flask --app web_app init-db
```

### Create the First Admin Account (Never Hardcoded)

```powershell
# Interactive (prompts securely with hidden password input)
flask --app web_app create-admin

# Or via environment variables
$env:ADMIN_FULL_NAME = "Site Administrator"
$env:ADMIN_USERNAME = "admin"
$env:ADMIN_EMAIL = "admin@example.com"
$env:ADMIN_PASSWORD = "<strong-password-min-10-chars>"
flask --app web_app create-admin
```

---

## Running Locally

### Start the Full-Stack Website
```powershell
python web_app.py
```
Open **`http://127.0.0.1:5000`** in your browser *(note: running locally only, not publicly deployed)*. If port `5000` is used by another local app, set `$env:FLASK_PORT = "5001"` before starting.

### Run the Existing CLI Independently
```powershell
python main.py --help
python main.py --source "sample_data/input" --destination "sample_data/output" --dry-run
python main.py --source "sample_data/input" --destination "sample_data/output"
python main.py --source "photos" --destination "organized" --recursive --verbose
```

### Clean Up Expired Temporary Job Workspaces
```powershell
flask --app web_app cleanup-jobs
```

---

## Testing & Quality Results

```powershell
pytest tests/unit tests/integration -q          # Existing CLI suite
pytest tests/web -q                             # Flask web + security suite
pytest -q --cov=src/file_organizer --cov=web --cov-branch --cov-report=term-missing
ruff check src web tests main.py web_app.py
mypy src/file_organizer web main.py web_app.py
python -m compileall -q src web tests main.py web_app.py
```

Latest verified results (Python 3.14.6, Windows):
- **CLI Suite:** `93 passed, 0 failed` (`2.98s`) — **90.29% line / 87.05% branch**
- **Web & Security Suite:** `29 passed, 0 failed` (`49.32s`) — **85.90% line / 62.13% branch**
- **Combined Suite:** **`122 passed, 0 failed`** (`55.85s`) — **87.43% line / 71.02% branch / 84.19% combined**
- **Ruff (format + lint):** `All checks passed` (`51 files formatted, 0 errors`)
- **Mypy (strict):** `Success: no issues found in 36 source files`
- **Bytecode Compilation:** `PASS (exit 0)`
- **Live HTTP E2E Smoke Check (`127.0.0.1:5001`):** Verified landing, registration, login, nested ZIP upload, dry-run with filter persistence, recursive execution + duplicate rename (`sunset_beach_1.jpg`), ZIP/TXT/CSV/JSON content accuracy, profile update, logout, and all Admin Portal routes (`200 OK`).
- **Automated Chrome Browser QA:** **Not performed** — Chrome DevTools could not connect (`DevToolsActivePort` not found). Enable `chrome://inspect/#remote-debugging` in Chrome to run visual browser automation.

---

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — CLI + Web architecture, DB schema & security design
- [docs/USER_GUIDE.md](docs/USER_GUIDE.md) — Full CLI & web walkthrough
- [docs/TESTING_REPORT.md](docs/TESTING_REPORT.md) — Detailed test, coverage, migration & HTTP verification report
- [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) — CodeAlpha submission report
- [docs/INTERNSHIP_DELIVERABLES.md](docs/INTERNSHIP_DELIVERABLES.md) — Demo video script, LinkedIn draft, checklists & 25+ viva Q&As

## License

MIT License — developed for the **CodeAlpha Python Programming Internship**.
