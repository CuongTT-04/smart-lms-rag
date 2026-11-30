import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403


_DEV_SECRET_MARKERS = ("dev-secret", "local-only", "change-before-production")
_configured_secret = os.getenv("DJANGO_SECRET_KEY", "").strip()
if len(_configured_secret) < 50 or any(marker in _configured_secret.lower() for marker in _DEV_SECRET_MARKERS):
    raise ImproperlyConfigured(
        "Production requires a strong DJANGO_SECRET_KEY (>= 50 chars, non-placeholder)."
    )
SECRET_KEY = _configured_secret

if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured("Production requires explicit non-wildcard DJANGO_ALLOWED_HOSTS.")

DEBUG = False
PASSWORD_RESET_PREVIEW = False

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
JWT_REFRESH_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
