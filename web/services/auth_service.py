"""Authentication, account lockout, password reset, and audit logging services."""

from __future__ import annotations

import hashlib
import secrets
import smtplib
from datetime import timedelta
from email.message import EmailMessage

from flask import current_app, has_request_context, request
from sqlalchemy import or_

from web.extensions import db
from web.models import ActivityLog, AdminAuditLog, PasswordResetToken, User, utcnow


class AuthError(ValueError):
    """Domain error raised for authentication or registration failures."""


def _client_ip() -> str | None:
    if not has_request_context():
        return None
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return (forwarded or request.remote_addr or "")[:64] or None


def log_user_activity(user_id: int, action: str, description: str) -> None:
    """Record a user activity event in ``activity_logs``."""
    entry = ActivityLog(
        user_id=user_id,
        action=action[:64],
        description=description[:500],
        ip_address=_client_ip(),
    )
    db.session.add(entry)
    db.session.commit()


def log_admin_audit(
    admin_id: int | None,
    action: str,
    *,
    target_user_id: int | None = None,
    details: str = "",
) -> None:
    """Record an immutable privileged action in ``admin_audit_logs``."""
    entry = AdminAuditLog(
        admin_id=admin_id,
        action=action[:64],
        target_user_id=target_user_id,
        details=details[:2000],
        ip_address=_client_ip(),
    )
    db.session.add(entry)
    db.session.commit()


def register_user(
    *,
    full_name: str,
    username: str,
    email: str,
    password: str,
) -> User:
    """Create a standard user account (never grants admin role)."""
    clean_name = full_name.strip()
    clean_username = username.strip().lower()
    clean_email = email.strip().lower()

    if User.query.filter(db.func.lower(User.email) == clean_email).first() is not None:
        raise AuthError("An account with that email address already exists.")
    if User.query.filter(db.func.lower(User.username) == clean_username).first() is not None:
        raise AuthError("That username is already taken. Please choose another.")

    user = User(
        full_name=clean_name,
        username=clean_username,
        email=clean_email,
        role="user",  # Strictly hardcoded: never grant admin via registration.
        is_active=True,
        is_suspended=False,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    log_user_activity(user.id, "account_registered", f"Registered account @{user.username}.")
    return user


def create_admin_account(
    *,
    full_name: str,
    username: str,
    email: str,
    password: str,
) -> User:
    """Create an administrator account strictly from CLI or environment setup."""
    clean_name = full_name.strip()
    clean_username = username.strip().lower()
    clean_email = email.strip().lower()

    if len(password) < 10:
        raise AuthError("Admin password must be at least 10 characters long.")
    if User.query.filter(db.func.lower(User.email) == clean_email).first() is not None:
        raise AuthError(f"Email {clean_email!r} is already registered.")
    if User.query.filter(db.func.lower(User.username) == clean_username).first() is not None:
        raise AuthError(f"Username {clean_username!r} is already registered.")

    admin = User(
        full_name=clean_name,
        username=clean_username,
        email=clean_email,
        role="admin",
        is_active=True,
        is_suspended=False,
    )
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()

    log_admin_audit(
        admin.id, "admin_created", target_user_id=admin.id, details="Created via CLI/env."
    )
    return admin


def authenticate_account(identifier: str, password: str, *, require_admin: bool = False) -> User:
    """Authenticate a user or admin with account lockout and role separation."""
    clean_id = identifier.strip().lower()
    user: User | None = User.query.filter(
        or_(
            db.func.lower(User.email) == clean_id,
            db.func.lower(User.username) == clean_id,
        )
    ).first()

    if user is None:
        raise AuthError("Invalid credentials. Please check your login details.")

    if user.is_locked:
        remaining = max(1, int((user.locked_until - utcnow()).total_seconds() // 60) + 1)  # type: ignore[operator]
        raise AuthError(
            f"Account temporarily locked due to repeated failed attempts. "
            f"Try again in {remaining} minute(s)."
        )

    if not user.check_password(password):
        max_attempts = int(current_app.config.get("MAX_LOGIN_ATTEMPTS", 5))
        lockout_minutes = int(current_app.config.get("LOCKOUT_MINUTES", 15))
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= max_attempts:
            user.locked_until = utcnow() + timedelta(minutes=lockout_minutes)
            user.failed_login_attempts = 0
        db.session.commit()
        raise AuthError("Invalid credentials. Please check your login details.")

    if not user.is_active:
        raise AuthError("This account has been deactivated. Contact an administrator.")
    if user.is_suspended:
        raise AuthError("This account is currently suspended. Contact an administrator.")

    if require_admin and not user.is_admin:
        raise AuthError("Administrator privileges are required for this portal.")
    if not require_admin and user.is_admin:
        raise AuthError("Administrator accounts must sign in through the Admin Portal.")

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login = utcnow()
    db.session.commit()

    if require_admin:
        log_admin_audit(
            user.id, "admin_login", target_user_id=user.id, details="Admin portal sign-in."
        )
    else:
        log_user_activity(user.id, "login", "Signed in to user dashboard.")
    return user


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_password_reset_token(email: str) -> tuple[User | None, str | None]:
    """Generate a single-use password reset token and store only its SHA-256 hash."""
    clean_email = email.strip().lower()
    user: User | None = User.query.filter(
        db.func.lower(User.email) == clean_email,
        User.role == "user",
    ).first()
    if user is None or not user.can_sign_in:
        return None, None

    # Invalidate previously unused tokens for this user.
    PasswordResetToken.query.filter_by(user_id=user.id, used_at=None).update({"used_at": utcnow()})

    raw_token = secrets.token_urlsafe(32)
    expiry_minutes = int(current_app.config.get("RESET_TOKEN_EXPIRY_MINUTES", 30))
    record = PasswordResetToken(
        user_id=user.id,
        token_hash=_hash_token(raw_token),
        expires_at=utcnow() + timedelta(minutes=expiry_minutes),
    )
    db.session.add(record)
    db.session.commit()

    log_user_activity(user.id, "password_reset_requested", "Password reset token generated.")
    return user, raw_token


def send_password_reset_email(recipient_email: str, reset_url: str) -> bool:
    """Attempt sending a password reset email when SMTP is configured."""
    mail_server = str(current_app.config.get("MAIL_SERVER", "")).strip()
    if not mail_server:
        return False

    msg = EmailMessage()
    msg["Subject"] = "Smart File Organizer Pro — Password Reset"
    msg["From"] = str(current_app.config.get("MAIL_SENDER", "noreply@fileorganizer.local"))
    msg["To"] = recipient_email
    msg.set_content(
        "You requested a password reset for your Smart File Organizer Pro account.\n\n"
        f"Reset link (valid for 30 minutes):\n{reset_url}\n\n"
        "If you did not request this, you can safely ignore this email."
    )

    port = int(current_app.config.get("MAIL_PORT", 587))
    use_tls = bool(current_app.config.get("MAIL_USE_TLS", True))
    username = str(current_app.config.get("MAIL_USERNAME", ""))
    password = str(current_app.config.get("MAIL_PASSWORD", ""))

    try:
        with smtplib.SMTP(mail_server, port, timeout=10) as smtp:
            if use_tls:
                smtp.starttls()
            if username and password:
                smtp.login(username, password)
            smtp.send_message(msg)
        return True
    except OSError as exc:
        current_app.logger.warning("Failed to send password reset email: %s", exc)
        return False


def verify_reset_token(raw_token: str) -> PasswordResetToken | None:
    """Return a valid unused ``PasswordResetToken`` record or None."""
    if not raw_token or len(raw_token) < 16:
        return None
    token_hash = _hash_token(raw_token)
    record: PasswordResetToken | None = PasswordResetToken.query.filter_by(
        token_hash=token_hash
    ).first()
    if record is None or not record.is_valid:
        return None
    return record


def consume_reset_token(record: PasswordResetToken, new_password: str) -> User:
    """Reset the user's password and mark the reset token as consumed."""
    user = record.user
    user.set_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    record.used_at = utcnow()
    db.session.commit()
    log_user_activity(user.id, "password_reset_completed", "Password updated via reset token.")
    return user
