# Internship Deliverables — Smart File Organizer Pro (v2.0)

## 1. Demo Video Script (3–4 Minutes)

1. **Intro (0:00–0:20):**  
   Introduce **Smart File Organizer Pro** for CodeAlpha Task 3 — now upgraded from a reliable stdlib CLI utility into a full-stack Flask web application with separate User and Admin portals.
2. **CLI Demo (0:20–1:00):**  
   Run `python main.py --help`, `--dry-run` on a copy of `sample_data/input`, and a `--recursive` run showing `sunset_beach.jpg -> sunset_beach_1.jpg` plus generated TXT/CSV/JSON reports.
3. **User Portal & File Organizer Web Demo (1:00–2:30):**  
   - Open `http://127.0.0.1:5000` (landing page).  
   - Register and sign in at `/auth/login`.  
   - Show `/dashboard` KPI cards and Chart.js activity chart.  
   - Open `/organizer`, drag-and-drop `sample_data/input` JPG/JPEG/TXT files (or a nested ZIP), show live upload progress bar.  
   - Click **Preview Organization** (dry-run), then **Start Organizing**.  
   - Download the organized **ZIP** and **TXT / CSV / JSON** reports, and show `/profile` history.
4. **Admin Portal & Security (2:30–3:20):**  
   - Sign in separately at `/admin/login`.  
   - Show `/admin/dashboard` analytics, `/admin/users` (suspend/activate), `/admin/jobs`, `/admin/audit-logs`, and `/admin/settings`.
5. **Testing & Wrap-Up (3:20–3:50):**  
   Show `pytest -q --cov=src/file_organizer --cov=web --cov-branch` (**122 passed**, **87.43% line / 71.02% branch**), clean `ruff`, and strict `mypy`.

---

## 2. Screenshots Checklist

- [ ] Landing page (desktop dark theme)
- [ ] User Registration & User Login pages
- [ ] User Dashboard (KPIs + Chart.js + recent jobs table)
- [ ] File Organizer Studio (drag-drop upload + settings panel)
- [ ] Dry-Run Preview & Execution Results table with Download buttons
- [ ] Mobile responsive view (`390x844`, collapsed hamburger sidebar)
- [ ] Admin Login page (amber restricted portal badge)
- [ ] Admin Dashboard (overview KPIs + line & doughnut charts)
- [ ] Admin Users Management & Audit Logs pages
- [ ] Terminal showing `pytest` (119 passed) + CLI demo output

---

## 3. GitHub Repository & Submission Checklist

- [x] Existing CLI & 93 tests preserved intact
- [x] Full-stack Flask web app integrated cleanly in `web/`
- [x] Alembic migration generated and verified (`SKIP_AUTO_CREATE_DB=1 flask db upgrade`)
- [x] Separate User & Admin portals with no hardcoded credentials
- [x] Security suite passing (CSRF, RBAC, IDOR, path traversal, ZIP slip/symlink/bomb)
- [x] `ruff`, `mypy`, and `compileall` all pass (`0` errors)
- [x] `.gitignore` excludes `.venv/`, `instance/`, `*.db`, `.secret_key`, caches, logs, and reports
- [ ] Manual browser walkthrough (Chrome DevTools remote debugging was unavailable during automated QA)
- [ ] Record demo video & capture screenshots above
- [ ] Approve commit & push to `https://github.com/loki2909-hub/CodeAlpha_FileOrganizer`
- [ ] Submit GitHub & LinkedIn post links to CodeAlpha

---

## 4. LinkedIn Project Post Draft

> Thrilled to unveil **Smart File Organizer Pro v2.0** for the **CodeAlpha Python Programming Internship (Task 3)** — now evolved into a **full-stack Flask web application** powered by the original Python automation CLI engine!
>
> Highlights:
> - Dual **User & Admin Portals** with strict server-side RBAC, scrypt hashing, lockout protection & CSRF
> - Isolated per-user workspaces (zero server path exposure)
> - Drag-and-drop multi-file & safe ZIP uploads (blocks ZIP slip, symlinks & compression-ratio bombs)
> - Live **Dry-Run Preview**, duplicate filename protection & **ZIP + TXT/CSV/JSON** downloads
> - Dark glassmorphic UI with real **Chart.js** analytics, user management & immutable admin audit logs
> - SQLite + **SQLAlchemy 2.1 + Alembic** migrations
> - **122 automated tests passing** (93 CLI + 29 Web/Security), clean `ruff` lint, and strict `mypy` typing
>
> GitHub: https://github.com/loki2909-hub/CodeAlpha_FileOrganizer
>
> #CodeAlpha #Python #Flask #FullStack #CyberSecurity #SoftwareEngineering #Automation

---

## 5. Viva Questions & Answers (25 Questions)

1. **How does the web app reuse the existing CLI engine?**  
   `web/services/organization_service.py` creates an `OrganizerConfig` pointing at the job's isolated `uploads/`, `output/`, and `reports/` folders and runs `FileOrganizer(config)` directly — zero duplicated move logic.
2. **Why never let users submit arbitrary server filesystem paths?**  
   Exposing server paths creates arbitrary file read/write/move vulnerabilities. Instead, uploads live strictly inside `instance/workspaces/<user_id>/<job_uuid>/`.
3. **How do you prevent ZIP slip / path traversal?**  
   `_sanitize_archive_relpath()` normalizes backslashes, rejects leading `/`, drive letters (`C:`), null bytes, and `..` segments, and verifies final resolved paths stay inside `uploads_dir`.
4. **How do you prevent ZIP bombs and symlink attacks?**  
   We inspect `ZipInfo.external_attr` for `S_IFLNK`, reject encrypted/nested ZIPs, enforce entry/uncompressed/per-file limits, check compression ratios (> 50:1), and stream-copy chunks with a live byte cap.
5. **How are User Login and Admin Login separated?**  
   Separate routes (`/auth/login` vs `/admin/login`), `session["auth_portal"]` markers, server-side `@admin_required` checks, and registration hardcoded to `role="user"`.
6. **How is the first admin created securely?**  
   Via `flask --app web_app create-admin` (interactive `getpass` prompt or environment variables). No default admin credentials exist in source code.
7. **How are passwords and reset tokens protected?**  
   Passwords use Werkzeug `scrypt` hashing. Reset tokens are `secrets.token_urlsafe(32)`, stored only as SHA-256 hashes, expire in 30 minutes, and are single-use.
8. **How does login lockout work?**  
   After 5 consecutive wrong passwords, `locked_until` is set to `now + 15 minutes` in SQLite, blocking even valid passwords until cooldown expires.
9. **How is CSRF protection implemented?**  
   Globally via `Flask-WTF` (`CSRFProtect`), hidden `csrf_token` inputs on every POST form, and `<meta name="csrf-token">` sent as `X-CSRFToken` on AJAX uploads.
10. **What prevents one user from downloading another user's files or reports?**  
    `_get_owned_job_or_404()` checks `job.user_id == current_user.id` and returns `403 Forbidden` on any mismatch.
11. **Why use `SKIP_AUTO_CREATE_DB=1` for Alembic migrations?**  
    To prevent `db.create_all()` in `create_app()` from creating tables before `flask db upgrade` runs on a fresh database.
12. **What SQLite foreign-key behavior did you enforce?**  
    `PRAGMA foreign_keys=ON` via SQLAlchemy's `connect` event listener, with `CASCADE` deletes for user jobs/records/logs and `SET NULL` for `admin_audit_logs.admin_id`.
13. **How are duplicate filenames handled without overwriting?**  
    The shared `SafeFileMover` checks reserved names and existing destination files and appends `_1`, `_2`, etc. before the original extension, preserving casing.
14. **Why use atomic `os.link` + `unlink` with an `O_EXCL` copy fallback?**  
    Hard-linking avoids TOCTOU overwrites and preserves metadata on the same volume; `O_EXCL` copy + `copystat` + byte-size verification safely handles cross-device moves with rollback on error.
15. **What does `--dry-run` / Preview Organization guarantee?**  
    It performs scanning, filtering, and duplicate-name reservation in memory without modifying or creating destination image files.
16. **Why did you upgrade the models to SQLAlchemy 2.x `Mapped[]` syntax?**  
    SQLAlchemy 2.1 enforces explicit `Mapped[]` / `mapped_column()` annotations for declarative classes and gives stronger mypy type safety.
17. **What security HTTP headers does the app send?**  
    `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Content-Security-Policy`.
18. **How do you prevent open redirects on login?**  
    `_safe_next_url()` accepts only local relative paths starting with a single `/`.
19. **Why keep `logs/` and `reports/` redacted with `~`?**  
    To avoid exposing local usernames or private home directories in shared logs or reports.
20. **How are dynamic settings managed without restarting the server?**  
    Admins edit `system_settings` rows in `/admin/settings`; `get_runtime_settings()` reads live limits on every upload request.
21. **What actions are written to `admin_audit_logs`?**  
    Admin creation, login, logout, user activation/deactivation, suspension/unsuspension, deletion, and system settings updates.
22. **What is the difference between line coverage and branch coverage?**  
    Line coverage measures statements executed (`87.43%` overall, `90.29%` CLI); branch coverage measures whether both True and False outcomes of every conditional ran (`71.02%` overall, `87.05%` CLI).
23. **How do you test `403`, CSRF, and ZIP-bomb protections safely?**  
    With isolated `tmp_path` SQLite DBs and in-memory `io.BytesIO` ZIP payloads inside `tests/web/test_security.py`.
24. **What happens if `email-validator` receives a `.local` address?**  
    It rejects reserved/special-use TLDs cleanly; valid domains like `@example.com` pass validation.
25. **What remains before public production deployment?**  
    Deploying behind a production WSGI server (`waitress`/`gunicorn`) + HTTPS reverse proxy with `SESSION_COOKIE_SECURE=true`, explicit `SECRET_KEY`, and configured SMTP.
