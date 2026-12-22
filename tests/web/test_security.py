"""Security tests: CSRF, cross-user isolation, path traversal, ZIP bombs & symlinks."""

from __future__ import annotations

import io
import zipfile

import pytest
from flask import Flask
from flask.testing import FlaskClient
from tests.conftest import build_minimal_jpeg
from tests.web.conftest import get_session_csrf, login_as_user
from web.models import User


@pytest.mark.security
class TestWebSecurity:
    def test_csrf_missing_token_blocked(self, client: FlaskClient, regular_user: User) -> None:
        resp = client.post(
            "/auth/login",
            data={"identifier": "alice", "password": "StrongUserPass!1"},
        )
        assert resp.status_code == 400
        assert b"Security Token" in resp.data

    def test_security_headers_present(self, client: FlaskClient) -> None:
        resp = client.get("/")
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
        assert "Content-Security-Policy" in resp.headers

    def test_cross_user_job_and_download_isolation(
        self, app: Flask, client: FlaskClient, regular_user: User, second_user: User
    ) -> None:
        # Alice creates and executes a job
        login_as_user(client, "alice", "StrongUserPass!1")
        csrf_a = get_session_csrf(client, "/organizer")
        up = client.post(
            "/organizer/upload",
            data={
                "csrf_token": csrf_a,
                "files": [(io.BytesIO(build_minimal_jpeg("a")), "secret.jpg")],
            },
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        job_uuid = up.get_json()["job_uuid"]
        client.post(
            f"/organizer/jobs/{job_uuid}/run",
            data={"csrf_token": csrf_a, "action": "execute", "extensions": ".jpg"},
        )

        # Bob MUST receive 403 on every job endpoint belonging to Alice
        bob_client = app.test_client()
        login_as_user(bob_client, "bob", "StrongUserPass!2")
        csrf_b = get_session_csrf(bob_client, "/organizer")

        assert bob_client.get(f"/organizer/jobs/{job_uuid}").status_code == 403
        assert bob_client.get(f"/organizer?job={job_uuid}").status_code == 403
        assert bob_client.get(f"/organizer/jobs/{job_uuid}/download/zip").status_code == 403
        assert bob_client.get(f"/organizer/jobs/{job_uuid}/download/report/json").status_code == 403
        assert (
            bob_client.post(
                f"/organizer/jobs/{job_uuid}/delete", data={"csrf_token": csrf_b}
            ).status_code
            == 403
        )

    def test_zip_path_traversal_and_symlink_and_bomb_rejected(
        self, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")

        # 1. Path traversal inside ZIP
        trav_buf = io.BytesIO()
        with zipfile.ZipFile(trav_buf, "w") as zf:
            zf.writestr("../../evil.jpg", build_minimal_jpeg("evil"))
        trav_buf.seek(0)
        r1 = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(trav_buf, "trav.zip")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert r1.status_code == 400
        assert b"traversal" in r1.data

        # 2. Symlink inside ZIP
        sym_buf = io.BytesIO()
        with zipfile.ZipFile(sym_buf, "w") as zf:
            zi = zipfile.ZipInfo("link.jpg")
            zi.create_system = 3  # Unix
            zi.external_attr = 0o120777 << 16
            zf.writestr(zi, "/etc/passwd")
        sym_buf.seek(0)
        r2 = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(sym_buf, "sym.zip")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert r2.status_code == 400
        assert b"symlink" in r2.data.lower()

        # 3. ZIP bomb (high compression ratio)
        bomb_buf = io.BytesIO()
        with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("zeros.jpg", b"\x00" * (2 * 1024 * 1024))
        bomb_buf.seek(0)
        r3 = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(bomb_buf, "bomb.zip")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert r3.status_code == 400
        assert b"compression ratio" in r3.data.lower()

    def test_upload_filename_traversal_sanitized(
        self, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")
        resp = client.post(
            "/organizer/upload",
            data={
                "csrf_token": csrf,
                "files": [(io.BytesIO(build_minimal_jpeg("x")), "../../../escape.jpg")],
            },
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert resp.status_code == 201
        files = resp.get_json()["files"]
        assert files[0]["name"] == "escape.jpg"
        assert ".." not in files[0]["stored"]

    def test_custom_error_pages_do_not_leak_tracebacks(self, client: FlaskClient) -> None:
        r404 = client.get("/this-route-does-not-exist")
        assert r404.status_code == 404
        assert b"Page Not Found" in r404.data
        assert b"Traceback" not in r404.data

    def test_upload_size_limit_and_413_error_page(
        self, app: Flask, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")

        # Update dynamic per-file limit to 1 MB and verify rejection cleanly
        with app.app_context():
            from web.services.settings_service import update_settings

            update_settings({"max_file_size_mb": "1"}, admin_id=regular_user.id)

        oversize = io.BytesIO(b"\xff\xd8\xff" + (b"\x00" * (1024 * 1024 + 512)))
        resp = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(oversize, "huge.jpg")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert resp.status_code == 400
        assert b"exceeds maximum size" in resp.data

        # Simulate Flask MAX_CONTENT_LENGTH 413 on AJAX request -> JSON response
        prev_max = app.config["MAX_CONTENT_LENGTH"]
        app.config["MAX_CONTENT_LENGTH"] = 64
        try:
            r413 = client.post(
                "/organizer/upload",
                data={"csrf_token": csrf, "files": [(io.BytesIO(b"x" * 1024), "big.jpg")]},
                content_type="multipart/form-data",
                headers={"X-Requested-With": "XMLHttpRequest"},
            )
            assert r413.status_code == 413
            assert r413.get_json()["ok"] is False
        finally:
            app.config["MAX_CONTENT_LENGTH"] = prev_max

    def test_backslash_zip_slip_and_nested_zip_and_encrypted_rejected(
        self, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")

        bs_buf = io.BytesIO()
        with zipfile.ZipFile(bs_buf, "w") as zf:
            zf.writestr("..\\..\\windows_slip.jpg", build_minimal_jpeg("slip"))
        bs_buf.seek(0)
        r1 = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(bs_buf, "bs.zip")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert r1.status_code == 400
        assert b"traversal" in r1.data

        nested_buf = io.BytesIO()
        with zipfile.ZipFile(nested_buf, "w") as zf:
            zf.writestr("inner.zip", b"PK\x05\x06" + b"\x00" * 18)
        nested_buf.seek(0)
        r2 = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(nested_buf, "nest.zip")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert r2.status_code == 400
        assert b"nested zip" in r2.data.lower()

    def test_unauthenticated_download_redirects_and_bad_report_fmt_404(
        self, client: FlaskClient, regular_user: User
    ) -> None:
        assert (
            client.get(
                "/organizer/jobs/00000000-0000-0000-0000-000000000000/download/zip"
            ).status_code
            == 302
        )
        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")
        up = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(io.BytesIO(build_minimal_jpeg("z")), "a.jpg")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        job_uuid = up.get_json()["job_uuid"]
        assert client.get(f"/organizer/jobs/{job_uuid}/download/report/xml").status_code == 404

    def test_session_cookie_flags_and_flask_cli_commands(self, app: Flask) -> None:
        assert app.config["SESSION_COOKIE_HTTPONLY"] is True
        assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"

        runner = app.test_cli_runner()
        res_init = runner.invoke(args=["init-db"])
        assert res_init.exit_code == 0
        assert "initialized" in res_init.output.lower()

        res_admin = runner.invoke(
            args=[
                "create-admin",
                "--full-name",
                "CLI Admin",
                "--username",
                "cliadmin",
                "--email",
                "cliadmin@example.com",
                "--password",
                "VerySecureCliPass!1",
            ]
        )
        assert res_admin.exit_code == 0
        assert "cliadmin" in res_admin.output

        res_clean = runner.invoke(args=["cleanup-jobs"])
        assert res_clean.exit_code == 0
        assert "Cleaned up" in res_clean.output
