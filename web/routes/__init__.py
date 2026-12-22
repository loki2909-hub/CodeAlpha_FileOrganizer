"""Flask blueprint exports."""

from web.routes.admin import admin_bp
from web.routes.auth import auth_bp
from web.routes.dashboard import dashboard_bp
from web.routes.main import main_bp
from web.routes.organizer import organizer_bp
from web.routes.profile import profile_bp

__all__ = [
    "admin_bp",
    "auth_bp",
    "dashboard_bp",
    "main_bp",
    "organizer_bp",
    "profile_bp",
]
