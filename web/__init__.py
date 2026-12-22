"""Flask application factory for Smart File Organizer Pro."""

from __future__ import annotations

import getpass
import logging
import os
import sys
from pathlib import Path
from typing import Any

import click
from flask import Flask, Response, jsonify, render_template, request
from flask_wtf.csrf import CSRFError

from file_organizer.config import format_bytes
from web.config import BaseConfig, DevelopmentConfig, ProductionConfig, TestingConfig
from web.extensions import csrf, db, login_manager, migrate
from web.models import User
from web.routes import admin_bp, auth_bp, dashboard_bp, main_bp, organizer_bp, profile_bp
from web.services.auth_service import AuthError, create_admin_account
from web.services.settings_service import ensure_default_settings, get_runtime_settings
from web.services.upload_service import cleanup_expired_workspaces

_SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))


def _resolve_config_class(name: str | None) -> type[BaseConfig]:
    env_name = (name or os.environ.get("FLASK_ENV") or "development").strip().lower()
    if env_name == "production":
        return ProductionConfig
    if env_name == "testing":
        return TestingConfig
    return DevelopmentConfig


def create_app(
    config_name: str | None = None,
    overrides: dict[str, Any] | None = None,
) -> Flask:
    """Create and configure the Smart File Organizer Pro Flask application."""
    cfg_class = _resolve_config_class(config_name)
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config.from_object(cfg_class)

    if overrides:
        app.config.update(overrides)

    instance_dir = Path(app.config["INSTANCE_DIR"]).resolve()
    workspace_root = Path(app.config["WORKSPACE_ROOT"]).resolve()
    instance_dir.mkdir(parents=True, exist_ok=True)
    workspace_root.mkdir(parents=True, exist_ok=True)
    app.config["INSTANCE_DIR"] = instance_dir
    app.config["WORKSPACE_ROOT"] = workspace_root

    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = cfg_class.resolve_secret_key(instance_dir)

    _configure_logging(app)
    _init_extensions(app)
    _register_blueprints(app)
    _register_template_helpers(app)
    _register_error_handlers(app)
    _register_security_headers(app)
    _register_cli_commands(app)

    with app.app_context():
        if not os.environ.get("SKIP_AUTO_CREATE_DB"):
            db.create_all()
            ensure_default_settings()

    return app


def _configure_logging(app: Flask) -> None:
    if app.testing:
        return
    handler = logging.StreamHandler()
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | web | %(message)s"))
    if not app.logger.handlers:
        app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        try:
            uid = int(user_id)
        except ValueError:
            return None
        return db.session.get(User, uid)


def _register_blueprints(app: Flask) -> None:
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(organizer_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(admin_bp)


def _register_template_helpers(app: Flask) -> None:
    @app.template_filter("human_bytes")
    def human_bytes_filter(value: int | None) -> str:
        return format_bytes(int(value or 0))

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        return {
            "app_name": app.config["APP_NAME"],
            "app_version": app.config["APP_VERSION"],
        }


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def apply_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net "
            "https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net; "
            "img-src 'self' data: blob:; "
            "connect-src 'self';",
        )
        return response


def _register_error_handlers(app: Flask) -> None:
    error_messages: dict[int, tuple[str, str]] = {
        400: (
            "Bad Request",
            "The request could not be processed. Please check your input and try again.",
        ),
        401: ("Unauthorized", "Authentication is required to access this resource."),
        403: ("Access Denied", "You do not have permission to view or perform that action."),
        404: ("Page Not Found", "The requested page or file job does not exist."),
        413: (
            "Upload Too Large",
            "The uploaded payload exceeds the maximum allowed server size limit.",
        ),
        500: (
            "Server Error",
            "An unexpected error occurred. Our logs have captured the issue safely.",
        ),
    }

    for status_code, (title, message) in error_messages.items():

        def _make_handler(code: int, heading: str, detail: str) -> Any:
            def _handler(err: object) -> Any:
                if code == 500:
                    app.logger.exception("Unhandled server error on %s", request.path)
                    db.session.rollback()
                if code == 413 and request.headers.get("X-Requested-With") == "XMLHttpRequest":
                    return jsonify({"ok": False, "error": detail}), 413
                return (
                    render_template(
                        "errors/error.html",
                        status_code=code,
                        title=heading,
                        message=detail,
                    ),
                    code,
                )

            _handler.__name__ = f"handle_{code}"
            return _handler

        app.register_error_handler(status_code, _make_handler(status_code, title, message))

    @app.errorhandler(CSRFError)
    def handle_csrf_error(_err: CSRFError) -> tuple[str, int]:
        return (
            render_template(
                "errors/error.html",
                status_code=400,
                title="Security Token Expired",
                message=(
                    "Your form session expired or the CSRF token was missing. "
                    "Please refresh and try again."
                ),
            ),
            400,
        )


def _register_cli_commands(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db_cmd() -> None:
        """Initialize database tables and default system settings."""
        db.create_all()
        ensure_default_settings()
        click.echo("Database initialized successfully.")

    @app.cli.command("create-admin")
    @click.option("--full-name", default=None, help="Admin full name (or ADMIN_FULL_NAME env).")
    @click.option("--username", default=None, help="Admin username (or ADMIN_USERNAME env).")
    @click.option("--email", default=None, help="Admin email (or ADMIN_EMAIL env).")
    @click.option("--password", default=None, help="Admin password (or ADMIN_PASSWORD env).")
    def create_admin_cmd(
        full_name: str | None,
        username: str | None,
        email: str | None,
        password: str | None,
    ) -> None:
        """Create an administrator account securely via env vars or prompts."""
        name = (full_name or os.environ.get("ADMIN_FULL_NAME") or "").strip()
        user = (username or os.environ.get("ADMIN_USERNAME") or "").strip()
        mail = (email or os.environ.get("ADMIN_EMAIL") or "").strip()
        pwd = password or os.environ.get("ADMIN_PASSWORD") or ""

        if not name:
            name = click.prompt("Admin Full Name")
        if not user:
            user = click.prompt("Admin Username")
        if not mail:
            mail = click.prompt("Admin Email")
        if not pwd:
            pwd = getpass.getpass("Admin Password (min 10 chars): ")
            confirm = getpass.getpass("Confirm Admin Password: ")
            if pwd != confirm:
                raise click.ClickException("Passwords do not match.")

        try:
            admin = create_admin_account(
                full_name=name,
                username=user,
                email=mail,
                password=pwd,
            )
        except AuthError as exc:
            raise click.ClickException(str(exc)) from exc

        click.echo(f"Created admin account: @{admin.username} ({admin.email})")

    @app.cli.command("cleanup-jobs")
    def cleanup_jobs_cmd() -> None:
        """Remove temporary workspaces older than configured retention hours."""
        settings = get_runtime_settings()
        removed = cleanup_expired_workspaces(settings.retention_hours)
        click.echo(
            f"Cleaned up {removed} expired workspace(s) (retention: {settings.retention_hours}h)."
        )
