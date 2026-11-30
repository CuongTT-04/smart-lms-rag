import os
from pathlib import Path

from .base import *  # noqa: F403


# Local Docker development; production requires its own HTTPS/static setup.
DEBUG = env_bool("DJANGO_DEBUG", True)
JWT_REFRESH_COOKIE_SECURE = env_bool("JWT_REFRESH_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_SECURE = env_bool("CSRF_COOKIE_SECURE", not DEBUG)
PASSWORD_RESET_PREVIEW = env_bool("PASSWORD_RESET_PREVIEW", True)
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DOCUMENTS_STORAGE_ROOT = Path(os.getenv("DOCUMENTS_STORAGE_ROOT", str(BASE_DIR / ".private" / "documents")))
ANNOUNCEMENTS_STORAGE_ROOT = Path(os.getenv("ANNOUNCEMENTS_STORAGE_ROOT", str(BASE_DIR / ".private" / "announcements")))
DOCUMENTS_MAX_BYTES = 20 * 1024 * 1024
DOCUMENTS_MAX_PAGES = 100
DOCUMENTS_TIMEOUT_SECONDS = 900
