"""Web authentication, lockout, password reset, and role-separation tests."""

from __future__ import annotations

import re

import pytest
from flask import Flask
from flask.testing import FlaskClient
from tests.web.conftest import extract_csrf, login_as_admin, login_as_user
from web.models import AdminAuditLog, PasswordResetToken, User


@pytest.mark.web
class TestAuthentication:
    def test_landing_page_loads(self, client: FlaskClient) -> None:
        resp = client.get("/")
        assert resp.status_code == 200
        assert b"Smart File Organizer" in resp.data

    def test_registration_creates_standard_user_and_hashes_password(
        self, app: Flask, client: FlaskClient
    ) -> None:
        page = client.get("/auth/register")
        token = extract_csrf(page.get_data(as_text=True))

        # Attempt injecting role=admin during registration — must be ignored!
        resp = client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "full_name": "Charlie Demo",
                "username": "charlie",
                "email": "charlie@example.com",
                "password": "SafePassword123",
                "confirm_password": "SafePassword123",
                "role": "admin",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"created" in resp.data

        with app.app_context():
            user = User.query.filter_by(username="charlie").first()
            assert user is not None
            assert user.role == "user"
            assert user.password_hash != "SafePassword123"
            assert user.check_password("SafePassword123") is True

    def test_duplicate_email_and_username_rejected(
        self, client: FlaskClient, regular_user: User
    ) -> None:
        token = extract_csrf(client.get("/auth/register").get_data(as_text=True))
        resp = client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "full_name": "Dup Email",
                "username": "newname",
                "email": regular_user.email,
                "password": "SafePassword123",
                "confirm_password": "SafePassword123",
            },
        )
        assert b"already exists" in resp.data

        token2 = extract_csrf(client.get("/auth/register").get_data(as_text=True))
        resp2 = client.post(
            "/auth/register",
            data={
                "csrf_token": token2,
                "full_name": "Dup User",
                "username": regular_user.username,
                "email": "unique@example.com",
                "password": "SafePassword123",
                "confirm_password": "SafePassword123",
            },
        )
        assert b"already taken" in resp2.data

    def test_login_logout_and_invalid_credentials_lockout(
        self, app: Flask, client: FlaskClient, regular_user: User
    ) -> None:
        # Invalid credentials 5 times trigger lockout
        for _ in range(5):
            token = extract_csrf(client.get("/auth/login").get_data(as_text=True))
            resp = client.post(
                "/auth/login",
                data={"csrf_token": token, "identifier": "alice", "password": "WrongPassword"},
            )
            assert b"Invalid credentials" in resp.data

        # 6th attempt even with valid password is locked out
        token = extract_csrf(client.get("/auth/login").get_data(as_text=True))
        locked_resp = client.post(
            "/auth/login",
            data={"csrf_token": token, "identifier": "alice", "password": "StrongUserPass!1"},
        )
        assert b"temporarily locked" in locked_resp.data

        # Clear lockout manually for sign-in/out test
        with app.app_context():
            u = User.query.filter_by(username="alice").first()
            assert u is not None
            u.locked_until = None
            from web.extensions import db

            db.session.commit()

        login_as_user(client)
        dash = client.get("/dashboard")
        assert dash.status_code == 200
        assert b"User Dashboard" in dash.data

        csrf = extract_csrf(dash.get_data(as_text=True))
        logout_resp = client.post("/auth/logout", data={"csrf_token": csrf}, follow_redirects=False)
        assert logout_resp.status_code == 302
        assert client.get("/dashboard").status_code == 302

    def test_role_separation_user_vs_admin_portals(
        self, client: FlaskClient, regular_user: User, admin_user: User
    ) -> None:
        # Admin cannot sign in through user login page
        token = extract_csrf(client.get("/auth/login").get_data(as_text=True))
        resp = client.post(
            "/auth/login",
            data={
                "csrf_token": token,
                "identifier": admin_user.username,
                "password": "VeryStrongAdminPass!99",
            },
        )
        assert b"Admin Portal" in resp.data

        # Regular user cannot sign in through admin login page
        admin_token = extract_csrf(client.get("/admin/login").get_data(as_text=True))
        resp2 = client.post(
            "/admin/login",
            data={
                "csrf_token": admin_token,
                "identifier": regular_user.username,
                "password": "StrongUserPass!1",
            },
        )
        assert b"Administrator privileges" in resp2.data

        # Regular user signed into user portal gets 403 on /admin/dashboard
        login_as_user(client)
        assert client.get("/admin/dashboard").status_code == 403

        # Admin portal sign-in succeeds and writes audit log
        admin_client = client.application.test_client()
        login_as_admin(admin_client)
        assert admin_client.get("/admin/dashboard").status_code == 200
        with client.application.app_context():
            assert AdminAuditLog.query.filter_by(action="admin_login").count() >= 1

    def test_forgot_and_reset_password_single_use(
        self, app: Flask, client: FlaskClient, regular_user: User
    ) -> None:
        token = extract_csrf(client.get("/auth/forgot-password").get_data(as_text=True))
        resp = client.post(
            "/auth/forgot-password",
            data={"csrf_token": token, "email": regular_user.email},
        )
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        match = re.search(r"/auth/reset-password/([A-Za-z0-9_-]+)", html)
        assert match is not None
        reset_token = match.group(1)

        with app.app_context():
            stored = PasswordResetToken.query.first()
            assert stored is not None
            # Token stored hashed, never plaintext
            assert stored.token_hash != reset_token

        reset_page = client.get(f"/auth/reset-password/{reset_token}")
        reset_csrf = extract_csrf(reset_page.get_data(as_text=True))
        post_reset = client.post(
            f"/auth/reset-password/{reset_token}",
            data={
                "csrf_token": reset_csrf,
                "password": "BrandNewPassword!9",
                "confirm_password": "BrandNewPassword!9",
            },
            follow_redirects=False,
        )
        assert post_reset.status_code == 302

        # Reusing the same reset token must fail
        reuse = client.get(f"/auth/reset-password/{reset_token}", follow_redirects=True)
        assert b"invalid or has expired" in reuse.data

        # Sign in with the new password
        login_as_user(client, identifier="alice", password="BrandNewPassword!9")

    def test_expired_reset_token_rejected(
        self, app: Flask, client: FlaskClient, regular_user: User
    ) -> None:
        from datetime import timedelta

        from web.extensions import db
        from web.models import utcnow
        from web.services.auth_service import create_password_reset_token

        with app.app_context():
            _, raw_token = create_password_reset_token(regular_user.email)
            assert raw_token is not None
            rec = PasswordResetToken.query.first()
            assert rec is not None
            rec.expires_at = utcnow() - timedelta(minutes=5)
            db.session.commit()

        resp = client.get(f"/auth/reset-password/{raw_token}", follow_redirects=True)
        assert b"invalid or has expired" in resp.data
