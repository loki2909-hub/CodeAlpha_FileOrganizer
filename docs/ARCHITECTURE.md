# Architecture — Smart File Organizer Pro (CLI + Web)

## 1. High-Level Dual-Interface Architecture

Smart File Organizer Pro uses a **single shared automation engine** (`src/file_organizer/`) exposed through two independent interfaces:

1. **CLI Utility (`main.py`):** Zero external dependencies (Python stdlib only). Organizes local directories directly.
2. **Full-Stack Web Platform (`web_app.py` / `web/`):** Flask 3.1 + SQLAlchemy 2.1 + Flask-Login + Flask-WTF + Flask-Migrate. Accepts browser uploads into isolated per-user, per-job workspaces and delegates scanning, filtering, duplicate-safe moving, and TXT/CSV/JSON report generation directly to `FileOrganizer` and `OrganizerConfig`.

```mermaid
flowchart TD
    U["Browser User / Admin"] --> W["Flask Blueprints (web/routes/*)"]
    C["Terminal User"] --> CLI["CLI (main.py / file_organizer.cli)"]
    W --> D["Auth & RBAC Decorators + CSRF"]
    D --> S["Web Services (auth, upload, organization, report, analytics, settings)"]
    S --> WS["Isolated Workspace: instance/workspaces/user_id/job_uuid/"]
    S --> DB[("SQLite + Alembic Migrations")]
    S --> ENG["Shared Engine: FileOrganizer (src/file_organizer/)"]
    CLI --> ENG
```

## 2. Database Schema (SQLAlchemy 2.x + Alembic)

Initial migration: `migrations/versions/4d6a68e0f3ea_initial_schema_for_users_jobs_files_.py`.

SQLite foreign keys are enforced on every connection via `PRAGMA foreign_keys=ON`.

| Table | Key Columns | Relationships & Constraints |
| --- | --- | --- |
| `users` | `id`, `full_name`, `username` (UQ, idx), `email` (UQ, idx), `password_hash`, `role` (`user`/`admin`, check), `is_active`, `is_suspended`, `failed_login_attempts`, `locked_until`, `created_at`, `updated_at`, `last_login` | Parent of `organization_jobs`, `activity_logs`, `password_reset_tokens` |
| `password_reset_tokens` | `id`, `user_id` (FK CASCADE), `token_hash` (UQ, SHA-256), `expires_at`, `used_at`, `created_at` | Single-use expiring tokens; plaintext never persisted |
| `organization_jobs` | `id`, `user_id` (FK CASCADE), `job_uuid` (UQ), `status` (check), `mode`, `recursive`, `verbose`, `extensions`, `min_size`, `max_size`, `modified_after`, `modified_before`, `files_uploaded`, `files_scanned`, `files_detected`, `files_moved`, `files_skipped`, `files_failed`, `duplicate_conflicts`, `total_bytes`, `duration`, `error_message`, `report_{txt,csv,json}_name`, `output_zip_name`, `created_at`, `completed_at` | Indexed on `user_id`, `job_uuid`, `status`, `created_at` |
| `file_records` | `id`, `job_id` (FK CASCADE), `original_name`, `stored_name`, `destination_name`, `file_extension`, `file_size`, `status`, `renamed_for_duplicate`, `error_message`, `created_at` | Per-file audit trail for each job |
| `activity_logs` | `id`, `user_id` (FK CASCADE), `action`, `description`, `ip_address`, `created_at` | User activity history |
| `admin_audit_logs` | `id`, `admin_id` (FK SET NULL), `action`, `target_user_id`, `details`, `ip_address`, `created_at` | Immutable admin security events |
| `system_settings` | `id`, `key` (UQ), `value`, `description`, `updated_by_id` (FK SET NULL), `updated_at` | Live admin-configurable limits & retention |

## 3. Security Architecture

- **Portal & Role Separation:**
  - `/auth/register` hardcodes `role="user"`.
  - `/auth/login` rejects admin accounts (`session["auth_portal"] = "user"`).
  - `/admin/login` enforces `user.role == "admin"` (`session["auth_portal"] = "admin"`).
  - `@admin_required` verifies authentication, active/non-suspended status, `role == "admin"`, and `auth_portal == "admin"` server-side.
- **No Arbitrary Server Paths:** Every web job operates strictly within `instance/workspaces/<user_id>/<job_uuid>/{uploads,output,reports,logs}`. Path containment is checked with `os.path.normcase()` prefix matching before every write and download.
- **Upload & ZIP Defenses (`upload_service.py`):**
  - Filename sanitization removes directory components, null bytes, and Windows-illegal chars while preserving safe Unicode and spaces.
  - Rejects disallowed extensions, per-file/per-job size overruns, and file-count overruns.
  - ZIP extraction rejects `..` and backslash traversal, absolute/drive paths, symlink members (`S_IFLNK`), encrypted archives, nested ZIPs, and compression-ratio bombs (> 50:1 by default).
- **Auth & Transport Hardening:** `scrypt` password hashing, 5-attempt lockout cooldown, global `Flask-WTF` CSRF protection, `HttpOnly`/`SameSite=Lax` cookies, optional `Secure` cookies, open-redirect prevention on `next`, and CSP/`nosniff`/`DENY` headers.
- **Privacy:** Logs and reports redact the user's home directory (`~`). Admins cannot view user password hashes or reset tokens in any UI route.

## 4. Module Map

- `src/file_organizer/` — `exceptions.py`, `config.py`, `filters.py`, `scanner.py`, `mover.py`, `logger.py`, `reporter.py`, `organizer.py`, `cli.py`, `__main__.py`, `__init__.py`.
- `web/` — `__init__.py`, `config.py`, `extensions.py`, `decorators.py`, `forms.py`, `models/{user,job,audit}.py`, `services/{auth,upload,organization,report,analytics,settings}_service.py`, `routes/{main,auth,dashboard,organizer,profile,admin}.py`.
- `web/templates/` — Dark glassmorphic Jinja2 templates + reusable sidebar/macros/modals/error pages.
- `web/static/` — `css/app.css` and `js/app.js` (drag-drop XHR progress uploader, confirmation dialogs, toasts, responsive sidebar).
