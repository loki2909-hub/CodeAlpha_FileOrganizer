"""Shared pytest fixtures for Smart File Organizer Pro web tests."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from web.extensions import db
from web.models import User
from web.services.auth_service import create_admin_account, register_user

from web import create_app

_CSRF_RE = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')
_META_CSRF_RE = re.compile(r'name="csrf-token"[^>]*content="([^"]+)"')


def extract_csrf(html: str) -> str:
    """Extract CSRF token from a rendered Flask HTML form or meta tag."""
    match = _CSRF_RE.search(html) or _META_CSRF_RE.search(html)
    assert match is not None, "CSRF token not found in HTML response"
    return match.group(1)


@pytest.fixture
def app(tmp_path: Path) -> Any:
    """Create an isolated Flask app with file-backed SQLite and temp workspaces."""
    instance_dir = tmp_path / "instance"
    workspace_root = instance_dir / "workspaces"
    application = create_app(
        "testing",
        overrides={
            "INSTANCE_DIR": instance_dir,
            "WORKSPACE_ROOT": workspace_root,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
            "SQLALCHEMY_ENGINE_OPTIONS": {},
            "SQLALCHEMY_SESSION_OPTIONS": {"expire_on_commit": False},
            "SECRET_KEY": "test-secret-key-for-automated-tests-only-0123456789",
            "MAX_CONTENT_LENGTH": 20 * 1024 * 1024,
        },
    )
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


def _detach(user: User) -> User:
    db.session.refresh(user)
    db.session.expunge(user)
    return user


@pytest.fixture
def regular_user(app: Flask) -> User:
    with app.app_context():
        return _detach(
            register_user(
                full_name="Alice Tester",
                username="alice",
                email="alice@example.com",
                password="StrongUserPass!1",
            )
        )


@pytest.fixture
def second_user(app: Flask) -> User:
    with app.app_context():
        return _detach(
            register_user(
                full_name="Bob Tester",
                username="bob",
                email="bob@example.com",
                password="StrongUserPass!2",
            )
        )


@pytest.fixture
def admin_user(app: Flask) -> User:
    with app.app_context():
        return _detach(
            create_admin_account(
                full_name="Portal Admin",
                username="siteadmin",
                email="admin@example.com",
                password="VeryStrongAdminPass!99",
            )
        )


def login_as_user(
    client: FlaskClient, identifier: str = "alice", password: str = "StrongUserPass!1"
) -> None:
    page = client.get("/auth/login")
    token = extract_csrf(page.get_data(as_text=True))
    resp = client.post(
        "/auth/login",
        data={"csrf_token": token, "identifier": identifier, "password": password},
        follow_redirects=False,
    )
    assert resp.status_code == 302


def login_as_admin(
    client: FlaskClient,
    identifier: str = "siteadmin",
    password: str = "VeryStrongAdminPass!99",
) -> None:
    page = client.get("/admin/login")
    token = extract_csrf(page.get_data(as_text=True))
    resp = client.post(
        "/admin/login",
        data={"csrf_token": token, "identifier": identifier, "password": password},
        follow_redirects=False,
    )
    assert resp.status_code == 302


def get_session_csrf(client: FlaskClient, path: str = "/organizer") -> str:
    page = client.get(path)
    return extract_csrf(page.get_data(as_text=True))
