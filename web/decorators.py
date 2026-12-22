"""Server-side authorization decorators for user and admin portals."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from flask import abort, flash, redirect, request, session, url_for
from flask_login import current_user, logout_user


def _verify_active_session() -> bool:
    if not current_user.is_authenticated:
        return False
    if not current_user.is_active or current_user.is_suspended:
        logout_user()
        session.clear()
        flash("Your account is inactive or suspended. Please contact an administrator.", "danger")
        return False
    return True


def user_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated, active, non-suspended standard user session."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not current_user.is_authenticated:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        if not _verify_active_session():
            return redirect(url_for("auth.login"))
        if current_user.is_admin:
            flash("Switch to a standard user account or use the Admin Portal.", "info")
            return redirect(url_for("admin.dashboard"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated server-verified administrator session."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not current_user.is_authenticated:
            flash("Administrator sign-in required.", "warning")
            return redirect(url_for("admin.login", next=request.full_path.rstrip("?")))
        if not _verify_active_session():
            return redirect(url_for("admin.login"))
        if not current_user.is_admin or session.get("auth_portal") != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped
