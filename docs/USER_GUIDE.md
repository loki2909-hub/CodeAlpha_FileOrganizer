# User Guide — Smart File Organizer Pro (CLI & Web)

## 1. Windows 11 Setup

```powershell
cd D:\CodeAlpha\CodeAlpha_FileOrganizer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install --no-deps -e .
```

## 2. Database Setup & Admin Account

Initialize the SQLite database via Alembic migrations:
```powershell
$env:SKIP_AUTO_CREATE_DB = "1"
flask --app web_app db upgrade
Remove-Item Env:SKIP_AUTO_CREATE_DB
flask --app web_app init-db
```

Create your first administrator account (never hardcoded):
```powershell
flask --app web_app create-admin
```
You will be prompted for full name, username, email, and a hidden password (minimum 10 characters). Alternatively supply `ADMIN_FULL_NAME`, `ADMIN_USERNAME`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` environment variables.

## 3. Starting the Web Application

```powershell
python web_app.py
```
Visit **`http://127.0.0.1:5000`**.

If port `5000` is already occupied by another local service:
```powershell
$env:FLASK_PORT = "5001"
python web_app.py
```

## 4. User Workflow

1. **Register (`/auth/register`):** Provide full name, username, valid email address (note: reserved TLDs like `.local` are rejected by `email-validator`), and password (min 8 chars).
2. **Sign In (`/auth/login`):** Use your username or email. Five consecutive failed attempts lock the account for 15 minutes.
3. **Dashboard (`/dashboard`):** View real KPIs, the 14-day Chart.js activity chart, recent activity feed, and searchable/paginated job history.
4. **File Organizer (`/organizer`):**
   - Drag and drop multiple images (or a `.zip` containing nested folders) into the upload zone and click **Upload to Secure Workspace**.
   - Adjust optional extensions (default `.jpg,.jpeg`), min/max size (e.g. `10KB`, `5MB`), date bounds, recursive mode (for ZIP folders), and verbose logging.
   - Click **Preview Organization** for a dry-run preview (zero file changes).
   - Click **Start Organizing** to execute the engine and generate downloadable outputs.
   - Click **Download Organized Files** (ZIP) or **Download TXT / CSV / JSON** reports.
   - Use **Cancel Operation & Clear Workspace** to abort staged jobs safely.
5. **Profile & History (`/profile`):** Update your name/email, change your password, search past jobs, download reports, delete single jobs, or clear your entire history.

## 5. Admin Portal Workflow

1. Sign in at **`/admin/login`** (separate from user login).
2. **Overview (`/admin/dashboard`):** Live user/job/file/storage metrics, daily registration & job charts, job status doughnut chart, recent jobs, and recent audit events.
3. **Users (`/admin/users`):** Search/paginate accounts, inspect user details, activate/deactivate, suspend/unsuspend, or safely delete standard users (cannot delete/suspend yourself or delete other admins).
4. **Jobs Monitor (`/admin/jobs`):** Filter and inspect any job's file records and failure messages.
5. **Audit Logs (`/admin/audit-logs`):** Search immutable admin security events (`admin_login`, `user_suspended`, `user_deleted`, `settings_updated`, etc.).
6. **System Settings (`/admin/settings`):** Update per-file size, total job size, file count, allowed extensions, ZIP bomb limits, and temporary workspace retention hours.

## 6. Standalone CLI Usage

The original CLI works completely independently of the web app:
```powershell
python main.py --help
python main.py --source "sample_data/input" --destination "sample_data/output" --dry-run
python main.py --source "sample_data/input" --destination "sample_data/output"
python main.py --source "photos" --destination "organized" --recursive --verbose
python main.py --source "photos" --destination "recent" --min-size 100KB --after 2026-01-01
```
