"""Local development settings (used by manage.py by default)."""

from .base import *  # noqa: F401,F403
from .base import env_bool, env_list, env_str

DEBUG = env_bool("DJANGO_DEBUG", True)

# A fixed, clearly-insecure key is acceptable ONLY for local development.
# production.py refuses to start without a real DJANGO_SECRET_KEY.
SECRET_KEY = env_str("DJANGO_SECRET_KEY") or "django-insecure-local-development-only-do-not-deploy"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["127.0.0.1", "localhost", "[::1]"])

# Email: base.py prints emails to the terminal unless EMAIL_HOST is set,
# in which case SMTP (e.g. Gmail) is used — the same as production.
