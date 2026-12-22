# Project Report — Smart File Organizer Pro (v2.0)

## 1. Project Summary

| Field | Details |
| --- | --- |
| Project Name | Smart File Organizer Pro |
| Internship | CodeAlpha — Python Programming Internship |
| Assignment | Task 3 — Task Automation with Python Scripts |
| Core Requirement | Move all `.jpg` files from a source folder to a new destination folder |
| Repository | `https://github.com/loki2909-hub/CodeAlpha_FileOrganizer` |
| Python Version | `3.14.6` (compatible with Python 3.11+) |
| Runtime Modes | Standalone CLI (`main.py`) + Full-Stack Flask Web App (`web_app.py`) |

## 2. Evolution & Scope

- **Phase 1 (CLI Automation Engine):** Delivered a modular, stdlib-only Python CLI fulfilling Task 3 with dry-run previews, duplicate filename renaming, recursive scanning guards, size/date filters, rotating logs, TXT/CSV/JSON reports, and 93 passing tests.
- **Phase 2 (Full-Stack Web Platform Upgrade):** Upgraded the same repository with a Flask + SQLAlchemy 2.x + Alembic web platform featuring separate User and Admin portals, isolated per-user upload workspaces, safe ZIP archive extraction, live drag-and-drop progress uploads, Chart.js analytics, dynamic system settings, immutable admin audit logs, custom error pages, and comprehensive security hardening — **reusing the exact CLI `FileOrganizer` engine without duplicating move logic**.

## 3. Verification Highlights

| Check | Actual Verified Result |
| --- | --- |
| Existing CLI tests (`tests/unit`, `tests/integration`) | **93 passed, 0 failed** (`2.98s`) |
| Web & security tests (`tests/web`) | **29 passed, 0 failed** (`49.32s`) |
| Combined pytest suite | **122 passed, 0 failed** (`55.85s`) |
| Line coverage (overall / CLI / web) | **87.43%** (`2232/2553`) / **90.29%** / **85.90%** |
| Branch coverage (overall / CLI / web) | **71.02%** (`446/628`) / **87.05%** / **62.13%** |
| Ruff format + lint | **All checks passed** (`51 files formatted, 0 errors`) |
| Mypy strict mode | **Success: no issues found in 36 source files** |
| Bytecode compilation (`compileall`) | **PASS (exit 0)** |
| Clean Alembic DB migration (`SKIP_AUTO_CREATE_DB=1`) | **PASS (upgrade repeatable, 7 tables + indexes + FKs verified)** |
| Live HTTP E2E smoke test (`127.0.0.1:5001`) | **PASS (landing, register, login, upload, dry-run, execute, ZIP+TXT/CSV/JSON, profile, logout, admin portal)** |
| Automated Chrome Browser UI verification | **Not performed** (Chrome remote debugging unavailable) |

## 4. Security Summary

All web uploads are strictly confined to per-user, per-job workspaces under `instance/workspaces/`. The app defends against CSRF, SQL injection (parameterized SQLAlchemy ORM), XSS (Jinja2 autoescaping + CSP), open redirects, cross-user IDOR (`403`), admin privilege escalation, brute-force logins (5-attempt lockout), filename traversal, ZIP slip (POSIX and backslash), ZIP symlinks, encrypted/nested ZIPs, and compression-ratio ZIP bombs. No secrets or default admin passwords are hardcoded.

## 5. Conclusion

Smart File Organizer Pro satisfies both the official CodeAlpha Task 3 automation assignment and full-stack web engineering standards, with verified backend logic, migrations, security controls, and documentation. Only live visual browser walkthrough (when Chrome remote debugging is enabled), demo video recording, and final Git commit/push approval remain.
