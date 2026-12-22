"""Environment-driven configuration classes for the Smart File Organizer Pro web app."""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Final

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
DEFAULT_INSTANCE_DIR: Final[Path] = PROJECT_ROOT / "instance"


def _load_or_create_secret_key(instance_dir: Path) -> str:
    """Return SECRET_KEY from environment or a persisted local random key.

    Never hardcodes a secret in source control.
    """
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key

    instance_dir.mkdir(parents=True, exist_ok=True)
    key_file = instance_dir / ".secret_key"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if len(stored) >= 32:
            return stored

    generated = secrets.token_hex(32)
    key_file.write_text(generated, encoding="utf-8")
    return generated


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


class BaseConfig:
    """Shared Flask configuration defaults."""

    APP_NAME: str = "Smart File Organizer Pro"
    APP_VERSION: str = "2.0.0"

    INSTANCE_DIR: Path = DEFAULT_INSTANCE_DIR
    WORKSPACE_ROOT: Path = DEFAULT_INSTANCE_DIR / "workspaces"
    SECRET_KEY: str = ""

    SQLALCHEMY_DATABASE_URI: str = (
        os.environ.get("DATABASE_URL")
        or f"sqlite:///{(DEFAULT_INSTANCE_DIR / 'file_organizer.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = _env_bool("SESSION_COOKIE_SECURE", False)
    REMEMBER_COOKIE_HTTPONLY: bool = True
    REMEMBER_COOKIE_SAMESITE: str = "Lax"
    REMEMBER_COOKIE_SECURE: bool = _env_bool("SESSION_COOKIE_SECURE", False)
    PERMANENT_SESSION_LIFETIME: timedelta = timedelta(
        minutes=_env_int("SESSION_TIMEOUT_MINUTES", 120)
    )

    # CSRF Protection
    WTF_CSRF_ENABLED: bool = True
    WTF_CSRF_TIME_LIMIT: int = 3600

    # Upload Limits (overridable dynamically via SystemSetting)
    MAX_CONTENT_LENGTH: int = _env_int("MAX_CONTENT_LENGTH_MB", 100) * 1024 * 1024
    DEFAULT_MAX_FILE_SIZE_MB: int = _env_int("MAX_FILE_SIZE_MB", 20)
    DEFAULT_MAX_JOB_SIZE_MB: int = _env_int("MAX_JOB_SIZE_MB", 80)
    DEFAULT_MAX_FILES_PER_JOB: int = _env_int("MAX_FILES_PER_JOB", 100)
    DEFAULT_ALLOWED_EXTENSIONS: str = ".jpg,.jpeg,.png,.webp,.gif,.bmp,.tiff,.txt,.csv,.pdf,.zip"
    DEFAULT_ZIP_MAX_ENTRIES: int = 200
    DEFAULT_ZIP_MAX_UNCOMPRESSED_MB: int = 100
    DEFAULT_ZIP_MAX_RATIO: int = 50
    DEFAULT_RETENTION_HOURS: int = 72

    # Account Lockout Protection
    MAX_LOGIN_ATTEMPTS: int = _env_int("MAX_LOGIN_ATTEMPTS", 5)
    LOCKOUT_MINUTES: int = _env_int("LOCKOUT_MINUTES", 15)

    # Password Reset Flow
    RESET_TOKEN_EXPIRY_MINUTES: int = 30
    ALLOW_DEV_RESET_PREVIEW: bool = _env_bool("ALLOW_DEV_RESET_PREVIEW", False)
    MAIL_SERVER: str = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT: int = _env_int("MAIL_PORT", 587)
    MAIL_USE_TLS: bool = _env_bool("MAIL_USE_TLS", True)
    MAIL_USERNAME: str = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD: str = os.environ.get("MAIL_PASSWORD", "")
    MAIL_SENDER: str = os.environ.get("MAIL_SENDER", "noreply@fileorganizer.local")

    # Pagination
    ITEMS_PER_PAGE: int = 10

    @classmethod
    def resolve_secret_key(cls, instance_dir: Path) -> str:
        """Load secret key from environment or instance secret file."""
        return _load_or_create_secret_key(instance_dir)


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""

    DEBUG: bool = True
    TESTING: bool = False


class ProductionConfig(BaseConfig):
    """Production configuration requiring explicit secure environment settings."""

    DEBUG: bool = False
    TESTING: bool = False
    SESSION_COOKIE_SECURE: bool = True
    REMEMBER_COOKIE_SECURE: bool = True


class TestingConfig(BaseConfig):
    """Isolated testing configuration."""

    DEBUG: bool = False
    TESTING: bool = True
    WTF_CSRF_ENABLED: bool = True
    SQLALCHEMY_DATABASE_URI: str = "sqlite:///:memory:"
    SESSION_COOKIE_SECURE: bool = False
    ALLOW_DEV_RESET_PREVIEW: bool = True
