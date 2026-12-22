"""User authentication routes: register, login, logout, forgot/reset password."""

from __future__ import annotations

from typing import Any

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_user, logout_user

from web.forms import ForgotPasswordForm, LoginForm, RegistrationForm, ResetPasswordForm
from web.services.auth_service import (
    AuthError,
    authenticate_account,
    consume_reset_token,
    create_password_reset_token,
    log_user_activity,
    register_user,
    send_password_reset_email,
    verify_reset_token,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _safe_next_url(target: str | None, *, fallback: str) -> str:
    """Allow only local relative redirects to prevent open-redirect attacks."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return fallback


@auth_bp.route("/register", methods=["GET", "POST"])
def register() -> Any:
    if current_user.is_authenticated and not current_user.is_admin:
        return redirect(url_for("dashboard.index"))

    form = RegistrationForm()
    if form.validate_on_submit():
        try:
            user = register_user(
                full_name=form.full_name.data or "",
                username=form.username.data or "",
                email=form.email.data or "",
                password=form.password.data or "",
            )
        except AuthError as exc:
            flash(str(exc), "danger")
        else:
            flash(
                f"Welcome, {user.full_name}! Your account has been created. Please sign in.",
                "success",
            )
            return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login() -> Any:
    if current_user.is_authenticated:
        if current_user.is_admin and session.get("auth_portal") == "admin":
            return redirect(url_for("admin.dashboard"))
        if not current_user.is_admin:
            return redirect(url_for("dashboard.index"))

    form = LoginForm()
    if form.validate_on_submit():
        try:
            user = authenticate_account(
                form.identifier.data or "",
                form.password.data or "",
                require_admin=False,
            )
        except AuthError as exc:
            flash(str(exc), "danger")
        else:
            session.clear()
            login_user(user, remember=bool(form.remember_me.data))
            session.permanent = True
            session["auth_portal"] = "user"
            flash(f"Welcome back, {user.full_name}!", "success")
            next_url = _safe_next_url(
                request.args.get("next"),
                fallback=url_for("dashboard.index"),
            )
            return redirect(next_url)

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
def logout() -> Any:
    if current_user.is_authenticated:
        if not current_user.is_admin:
            log_user_activity(current_user.id, "logout", "Signed out from user portal.")
        logout_user()
    session.clear()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password() -> Any:
    form = ForgotPasswordForm()
    dev_reset_url: str | None = None

    if form.validate_on_submit():
        user, raw_token = create_password_reset_token(form.email.data or "")
        if user is not None and raw_token is not None:
            reset_url = url_for("auth.reset_password", token=raw_token, _external=True)
            email_sent = send_password_reset_email(user.email, reset_url)
            if not email_sent and current_app.config.get("ALLOW_DEV_RESET_PREVIEW"):
                dev_reset_url = reset_url

        # Generic confirmation avoids leaking which emails exist in the database.
        flash(
            "If an eligible account matches that email, a password reset link has been prepared.",
            "info",
        )

    return render_template(
        "auth/forgot_password.html",
        form=form,
        dev_reset_url=dev_reset_url,
    )


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str) -> Any:
    record = verify_reset_token(token)
    if record is None:
        flash("That password reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        consume_reset_token(record, form.password.data or "")
        flash("Your password has been updated. Please sign in with your new password.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", form=form, token=token)
