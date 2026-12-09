"""
Production settings.

Required environment variables:
    DJANGO_SECRET_KEY       long random string (never commit it)
    DJANGO_ALLOWED_HOSTS    comma-separated host names, e.g. "adnan.dev,www.adnan.dev"

See README.md ("Deployment") for persistent-storage requirements for SQLite and media.
"""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403
from .base import STORAGES, env_bool, env_int, env_list, env_str

DEBUG = False

SECRET_KEY = env_str("DJANGO_SECRET_KEY")
if not SECRET_KEY or SECRET_KEY.startswith("django-insecure") or len(SECRET_KEY) < 40:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a long random value (40+ chars) in production. "
        "Generate one with: python -c \"from django.core.management.utils import "
        "get_random_secret_key as g; print(g())\""
    )

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must be set in production.")

# Origins allowed to submit forms over HTTPS, e.g. "https://adnan.dev".
CSRF_TRUSTED_ORIGINS = env_list(
    "DJANGO_CSRF_TRUSTED_ORIGINS", [f"https://{host}" for host in ALLOWED_HOSTS]
)

# HTTPS / cookies
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# Start conservatively (1 hour); raise to 31536000 once HTTPS is confirmed stable.
SECURE_HSTS_SECONDS = env_int("DJANGO_SECURE_HSTS_SECONDS", 3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = env_bool("DJANGO_SECURE_HSTS_PRELOAD", False)

# Only enable when a trusted reverse proxy terminates TLS and sets this header.
if env_bool("DJANGO_BEHIND_TLS_PROXY", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Hashed + compressed static files served by WhiteNoise (`collectstatic` required).
STORAGES = {
    **STORAGES,
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Uploaded media is NOT served by Django when DEBUG=False. Configure your web
# server / host to serve MEDIA_ROOT at MEDIA_URL (see README "Deployment").
