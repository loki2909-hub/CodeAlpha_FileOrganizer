"""Web tests for admin portal, user management, job monitor, settings, and audits."""

from __future__ import annotations

import pytest
from flask import Flask
from flask.testing import FlaskClient
from tests.web.conftest import extract_csrf, login_as_admin
from web.models import AdminAuditLog, User


@pytest.mark.web
class TestAdminPortal:
    def test_admin_pages_require_admin_auth(self, client: FlaskClient) -> None:
        for path in (
            "/admin/dashboard",
            "/admin/users",
            "/admin/jobs",
            "/admin/audit-logs",
            "/admin/settings",
        ):
            resp = client.get(path)
            assert resp.status_code == 302
            assert "/admin/login" in resp.headers["Location"]

    def test_admin_user_suspend_deactivate_and_delete_audited(
        self, app: Flask, client: FlaskClient, admin_user: User, regular_user: User
    ) -> None:
        login_as_admin(client)
        users_page = client.get("/admin/users?q=alice")
        assert users_page.status_code == 200
        assert b"alice@example.com" in users_page.data
        csrf = extract_csrf(users_page.get_data(as_text=True))

        # Suspend user
        susp = client.post(
            f"/admin/users/{regular_user.id}/toggle-suspend",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert b"suspended" in susp.data

        # Suspended user cannot log in
        user_client = app.test_client()
        u_csrf = extract_csrf(user_client.get("/auth/login").get_data(as_text=True))
        denied = user_client.post(
            "/auth/login",
            data={"csrf_token": u_csrf, "identifier": "alice", "password": "StrongUserPass!1"},
        )
        assert b"suspended" in denied.data

        # Deactivate & delete user
        client.post(f"/admin/users/{regular_user.id}/toggle-active", data={"csrf_token": csrf})
        del_resp = client.post(
            f"/admin/users/{regular_user.id}/delete",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert b"deleted" in del_resp.data

        with app.app_context():
            assert User.query.filter_by(username="alice").first() is None
            actions = {row.action for row in AdminAuditLog.query.all()}
            assert "user_suspended" in actions
            assert "user_deactivated" in actions
            assert "user_deleted" in actions

    def test_admin_settings_update_and_dashboard_charts(
        self, app: Flask, client: FlaskClient, admin_user: User
    ) -> None:
        login_as_admin(client)
        dash = client.get("/admin/dashboard")
        assert dash.status_code == 200
        assert b"adminActivityChart" in dash.data

        settings_page = client.get("/admin/settings")
        csrf = extract_csrf(settings_page.get_data(as_text=True))
        save = client.post(
            "/admin/settings",
            data={
                "csrf_token": csrf,
                "max_file_size_mb": 15,
                "max_job_size_mb": 60,
                "max_files_per_job": 50,
                "allowed_extensions": ".jpg,.jpeg,.png",
                "zip_max_entries": 100,
                "zip_max_uncompressed_mb": 80,
                "zip_max_ratio": 40,
                "retention_hours": 48,
            },
            follow_redirects=True,
        )
        assert save.status_code == 200
        assert b"saved successfully" in save.data

        with app.app_context():
            assert AdminAuditLog.query.filter_by(action="settings_updated").count() == 1

    def test_admin_jobs_audit_logs_and_user_detail_pages(
        self, client: FlaskClient, admin_user: User, regular_user: User
    ) -> None:
        login_as_admin(client)
        assert client.get(f"/admin/users/{regular_user.id}").status_code == 200
        assert client.get("/admin/jobs?status=completed").status_code == 200
        assert client.get("/admin/audit-logs?q=admin_login").status_code == 200
        # Prevent self-delete / self-suspend
        csrf = extract_csrf(client.get("/admin/users").get_data(as_text=True))
        self_susp = client.post(
            f"/admin/users/{admin_user.id}/toggle-suspend",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert b"cannot suspend your own" in self_susp.data

        # External Referer header must not cause open redirect
        ext_resp = client.post(
            f"/admin/users/{regular_user.id}/toggle-active",
            data={"csrf_token": csrf},
            headers={"Referer": "https://evil.example/phish"},
            follow_redirects=False,
        )
        assert ext_resp.status_code == 302
        assert ext_resp.headers["Location"].endswith("/admin/users")
