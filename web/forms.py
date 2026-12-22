"""WTForms definitions with CSRF and strict input validation."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    EmailField,
    IntegerField,
    PasswordField,
    StringField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Regexp,
)


class RegistrationForm(FlaskForm):
    """Standard user registration form (never exposes role selection)."""

    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
    )
    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=32),
            Regexp(
                r"^[A-Za-z0-9_.-]+$",
                message=(
                    "Username may only contain letters, numbers, dots, underscores, and hyphens."
                ),
            ),
        ],
    )
    email = EmailField(
        "Email Address",
        validators=[DataRequired(), Email(), Length(max=255)],
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8, max=128, message="Password must be at least 8 characters long."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )


class LoginForm(FlaskForm):
    """Shared sign-in form for user and admin login portals."""

    identifier = StringField(
        "Email or Username",
        validators=[DataRequired(), Length(min=3, max=255)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=1, max=128)],
    )
    remember_me = BooleanField("Keep me signed in")


class ForgotPasswordForm(FlaskForm):
    """Request a password reset link by email."""

    email = EmailField(
        "Email Address",
        validators=[DataRequired(), Email(), Length(max=255)],
    )


class ResetPasswordForm(FlaskForm):
    """Set a new password using a verified reset token."""

    password = PasswordField(
        "New Password",
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )


class ProfileUpdateForm(FlaskForm):
    """Update basic user profile details."""

    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
    )
    email = EmailField(
        "Email Address",
        validators=[DataRequired(), Email(), Length(max=255)],
    )


class ChangePasswordForm(FlaskForm):
    """Authenticated user password change form."""

    current_password = PasswordField(
        "Current Password",
        validators=[DataRequired()],
    )
    new_password = PasswordField(
        "New Password",
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[
            DataRequired(),
            EqualTo("new_password", message="Passwords must match."),
        ],
    )


class SystemSettingsForm(FlaskForm):
    """Administrator-editable global upload, archive, and retention policies."""

    max_file_size_mb = IntegerField(
        "Max File Size (MB)",
        validators=[DataRequired(), NumberRange(min=1, max=500)],
    )
    max_job_size_mb = IntegerField(
        "Max Total Upload per Job (MB)",
        validators=[DataRequired(), NumberRange(min=1, max=1000)],
    )
    max_files_per_job = IntegerField(
        "Max Files per Job",
        validators=[DataRequired(), NumberRange(min=1, max=2000)],
    )
    allowed_extensions = StringField(
        "Allowed Extensions (comma-separated)",
        validators=[DataRequired(), Length(min=2, max=400)],
    )
    zip_max_entries = IntegerField(
        "Max ZIP Entries",
        validators=[DataRequired(), NumberRange(min=1, max=5000)],
    )
    zip_max_uncompressed_mb = IntegerField(
        "Max ZIP Uncompressed Size (MB)",
        validators=[DataRequired(), NumberRange(min=1, max=2000)],
    )
    zip_max_ratio = IntegerField(
        "Max ZIP Compression Ratio",
        validators=[DataRequired(), NumberRange(min=5, max=200)],
    )
    retention_hours = IntegerField(
        "Temporary Workspace Retention (Hours)",
        validators=[DataRequired(), NumberRange(min=1, max=720)],
    )
