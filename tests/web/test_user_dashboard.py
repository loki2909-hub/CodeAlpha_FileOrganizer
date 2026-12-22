"""Web tests for user dashboard, profile updates, password change, and history."""

from __future__ import annotations

import pytest
from flask import Flask
from flask.testing import FlaskClient
from tests.web.conftest import extract_csrf, login_as_user
from web.models import User


@pytest.mark.web
class TestUserDashboardAndProfile:
    def test_dashboard_requires_login(self, client: FlaskClient) -> None:
        resp = client.get("/dashboard")
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]

    def test_dashboard_renders_real_kpis_and_search(
        self, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        resp = client.get("/dashboard?q=nonexistent&status=completed")
        assert resp.status_code == 200
        assert b"No organization jobs yet" in resp.data
        assert b"userActivityChart" in resp.data

    def test_profile_update_and_change_password(
        self, app: Flask, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        page = client.get("/profile")
        assert page.status_code == 200
        csrf = extract_csrf(page.get_data(as_text=True))

        upd = client.post(
            "/profile/update",
            data={"csrf_token": csrf, "full_name": "Alice Updated", "email": "alice2@example.com"},
            follow_redirects=True,
        )
        assert upd.status_code == 200
        assert b"Profile updated" in upd.data

        pw_wrong = client.post(
            "/profile/change-password",
            data={
                "csrf_token": csrf,
                "current_password": "WrongPassword",
                "new_password": "NewPassword!99",
                "confirm_password": "NewPassword!99",
            },
            follow_redirects=True,
        )
        assert b"incorrect" in pw_wrong.data

        pw_ok = client.post(
            "/profile/change-password",
            data={
                "csrf_token": csrf,
                "current_password": "StrongUserPass!1",
                "new_password": "NewPassword!99",
                "confirm_password": "NewPassword!99",
            },
            follow_redirects=True,
        )
        assert b"changed successfully" in pw_ok.data

        with app.app_context():
            u = User.query.filter_by(username="alice").first()
            assert u is not None
            assert u.full_name == "Alice Updated"
            assert u.check_password("NewPassword!99") is True

    def test_profile_duplicate_email_rejected_and_clear_history(
        self,
        app: Flask,
        client: FlaskClient,
        regular_user: User,
        second_user: User,
    ) -> None:
        import io

        from tests.conftest import build_minimal_jpeg
        from tests.web.conftest import get_session_csrf
        from web.models import OrganizationJob

        login_as_user(client)
        csrf = get_session_csrf(client, "/profile")

        dup = client.post(
            "/profile/update",
            data={"csrf_token": csrf, "full_name": "Alice", "email": second_user.email},
            follow_redirects=True,
        )
        assert b"already in use" in dup.data

        # Upload one job, then clear history
        up = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(io.BytesIO(build_minimal_jpeg("h")), "h.jpg")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert up.status_code == 201
        cleared = client.post(
            "/profile/clear-history",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert cleared.status_code == 200
        assert b"Cleared 1 job(s)" in cleared.data
        with app.app_context():
            assert OrganizationJob.query.filter_by(user_id=regular_user.id).count() == 0
