"""
Shared Django settings for the Muhammad Adnan portfolio + CMS.

Environment-specific values live in ``development.py`` and ``production.py``.
Secrets and deployment-specific values are read from environment variables
(optionally loaded from a ``.env`` file in the project root).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# adnan-portfolio/  (config/settings/base.py -> parents[2])
BASE_DIR = Path(__file__).resolve().parents[2]

# Load .env if present. Real environment variables always take precedence.
load_dotenv(BASE_DIR / ".env", override=False)


# --------------------------------------------------------------------------
# Small helpers for reading typed environment variables
# --------------------------------------------------------------------------
def env_str(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    try:
        return int(value) if value else default
    except ValueError:
        return default


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    value = os.environ.get(name, "")
    items = [item.strip() for item in value.split(",") if item.strip()]
    return items if items else list(default or [])


# --------------------------------------------------------------------------
# Core
# --------------------------------------------------------------------------
SECRET_KEY = env_str("DJANGO_SECRET_KEY")  # validated per environment
DEBUG = False
ALLOWED_HOSTS: list[str] = []

INSTALLED_APPS = [
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Third party
    "axes",
    # Project apps
    "apps.core",
    "apps.portfolio",
    "apps.dashboard",
    "apps.contact",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Must be last: login throttling / lockout handling.
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site",
                "apps.dashboard.context_processors.dashboard",
            ],
        },
    },
]


# --------------------------------------------------------------------------
# Database: SQLite only (db.sqlite3 is created by `python manage.py migrate`)
# --------------------------------------------------------------------------
SQLITE_PATH = Path(env_str("SQLITE_PATH") or (BASE_DIR / "db.sqlite3"))

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": SQLITE_PATH,
        "OPTIONS": {
            # Wait up to 20s for a lock instead of failing immediately.
            "timeout": 20,
            # Take the write lock at the start of a transaction to avoid
            # "database is locked" errors under concurrent writes.
            "transaction_mode": "IMMEDIATE",
            # WAL improves read/write concurrency for a small web app.
            "init_command": (
                "PRAGMA journal_mode=WAL;"
                "PRAGMA synchronous=NORMAL;"
                "PRAGMA foreign_keys=ON;"
            ),
        },
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
AUTHENTICATION_BACKENDS = [
    # Must come first so it can block locked-out attempts.
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "dashboard:login"
LOGIN_REDIRECT_URL = "dashboard:overview"
LOGOUT_REDIRECT_URL = "dashboard:login"

# Login throttling (django-axes): lock a username+IP pair after N failures.
AXES_FAILURE_LIMIT = env_int("LOGIN_FAILURE_LIMIT", 5)
AXES_COOLOFF_TIME = env_int("LOGIN_COOLOFF_MINUTES", 15) / 60  # hours
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "registration/locked_out.html"
AXES_CLIENT_IP_CALLABLE = "apps.core.security.get_client_ip"
AXES_VERBOSE = False
# Number of trusted reverse proxies in front of Django (0 = use REMOTE_ADDR).
TRUSTED_PROXY_COUNT = env_int("TRUSTED_PROXY_COUNT", 0)

# Django's built-in /admin/ is disabled by default; the CMS lives at /admin-panel/.
DJANGO_ADMIN_ENABLED = env_bool("DJANGO_ADMIN_ENABLED", False)
DJANGO_ADMIN_URL = env_str("DJANGO_ADMIN_URL", "django-admin/").strip("/") + "/"


# --------------------------------------------------------------------------
# Internationalisation
# --------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = env_str("TIME_ZONE", "Asia/Karachi")
USE_I18N = True
USE_TZ = True


# --------------------------------------------------------------------------
# Static files (application assets) and media (user uploads)
# --------------------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env_str("MEDIA_ROOT") or (BASE_DIR / "media"))

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# Upload limits (megabytes). Enforced server-side by form validators.
MAX_IMAGE_UPLOAD_MB = env_int("MAX_IMAGE_UPLOAD_MB", 10)
MAX_VIDEO_UPLOAD_MB = env_int("MAX_VIDEO_UPLOAD_MB", 150)
MAX_RESUME_UPLOAD_MB = env_int("MAX_RESUME_UPLOAD_MB", 10)

# Files larger than this are streamed to a temp file instead of held in RAM.
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
# Non-file POST data cap (forms, not uploads).
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o644
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o755


# --------------------------------------------------------------------------
# Email (optional). Contact messages are ALWAYS saved to SQLite first; an
# email notification is attempted afterwards when a recipient is configured
# (Dashboard → Settings, or CONTACT_NOTIFY_EMAIL). SMTP credentials live only
# in environment variables — never in the database or the dashboard.
# --------------------------------------------------------------------------
EMAIL_HOST = env_str("EMAIL_HOST")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER")
# Gmail shows App Passwords as "abcd efgh ijkl mnop"; spaces are not part of it.
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD").replace(" ", "")
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)  # port 465
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True) and not EMAIL_USE_SSL  # port 587
EMAIL_TIMEOUT = env_int("EMAIL_TIMEOUT", 10)
# SMTP is used automatically once EMAIL_HOST is set; otherwise emails are
# printed to the terminal (handy for local testing).
EMAIL_BACKEND = env_str("EMAIL_BACKEND") or (
    "django.core.mail.backends.smtp.EmailBackend"
    if EMAIL_HOST
    else "django.core.mail.backends.console.EmailBackend"
)
# Gmail only sends "from" the authenticated account, so default to it.
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL") or EMAIL_HOST_USER or "webmaster@localhost"
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Fallback recipient if none is set in Dashboard → Settings.
CONTACT_NOTIFY_EMAIL = env_str("CONTACT_NOTIFY_EMAIL")


# --------------------------------------------------------------------------
# Security defaults shared by all environments
# --------------------------------------------------------------------------
# No page may be framed. The dashboard's live appearance preview opts in per
# view with @xframe_options_sameorigin instead of loosening this globally.
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 12  # 12 hours
CSRF_FAILURE_VIEW = "apps.core.views.csrf_failure"


# --------------------------------------------------------------------------
# Content-Security-Policy header (see apps/core/middleware.py)
CSP_ENABLED = env_bool("CSP_ENABLED", True)

# Map Django's "error" message level to a CSS class we style.
from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {message_constants.ERROR: "error"}

# Contact form: max submissions per IP address per hour.
CONTACT_RATE_LIMIT_PER_HOUR = env_int("CONTACT_RATE_LIMIT_PER_HOUR", 5)


# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{asctime}] {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": env_str("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        # Only lockouts/repeated failures, not every successful login.
        "axes": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}
