"""
Production settings guards. Each case runs in a fresh interpreter so the
production module is imported cleanly with a controlled environment.
"""

import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOOD_KEY = "x" * 30 + "-production-test-key-0123456789"


def run_production_import(extra_env: dict[str, str]) -> subprocess.CompletedProcess:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("DJANGO_")
    }
    env.update(extra_env)
    env["DJANGO_SETTINGS_MODULE"] = "config.settings.production"
    code = (
        "import django; django.setup(); from django.conf import settings as s; "
        "print(s.DEBUG, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.SECURE_SSL_REDIRECT)"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


class ProductionSettingsTests(SimpleTestCase):
    def test_refuses_missing_secret_key(self):
        result = run_production_import(
            {"DJANGO_SECRET_KEY": "", "DJANGO_ALLOWED_HOSTS": "example.com"}
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", result.stderr)

    def test_refuses_insecure_dev_key(self):
        result = run_production_import(
            {
                "DJANGO_SECRET_KEY": "django-insecure-local-development-only-do-not-deploy",
                "DJANGO_ALLOWED_HOSTS": "example.com",
            }
        )
        self.assertNotEqual(result.returncode, 0)

    def test_refuses_missing_allowed_hosts(self):
        result = run_production_import({"DJANGO_SECRET_KEY": GOOD_KEY, "DJANGO_ALLOWED_HOSTS": ""})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_ALLOWED_HOSTS", result.stderr)

    def test_secure_defaults_with_valid_env(self):
        result = run_production_import(
            {"DJANGO_SECRET_KEY": GOOD_KEY, "DJANGO_ALLOWED_HOSTS": "example.com", "DJANGO_DEBUG": "True"}
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        # DEBUG stays False even if DJANGO_DEBUG=True is set.
        self.assertEqual(result.stdout.strip(), "False True True True")


def run_development_settings(extra_env: dict[str, str]) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "EMAIL_", "DEFAULT_FROM"))}
    env.update(extra_env)
    env["DJANGO_SETTINGS_MODULE"] = "config.settings.development"
    code = (
        "import django; django.setup(); from django.conf import settings as s; "
        "print(s.EMAIL_BACKEND); print(s.EMAIL_HOST_PASSWORD); print(s.DEFAULT_FROM_EMAIL); "
        "print(s.EMAIL_USE_TLS, s.EMAIL_USE_SSL)"
    )
    return subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT, env=env,
                          capture_output=True, text=True, timeout=60)


class EmailSettingsTests(SimpleTestCase):
    def test_console_backend_without_smtp_host(self):
        result = run_development_settings({"EMAIL_HOST": ""})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[0], "django.core.mail.backends.console.EmailBackend")

    def test_gmail_smtp_configuration(self):
        result = run_development_settings({
            "EMAIL_HOST": "smtp.gmail.com", "EMAIL_PORT": "587", "EMAIL_HOST_USER": "me@gmail.com",
            "EMAIL_HOST_PASSWORD": "abcd efgh ijkl mnop", "EMAIL_USE_TLS": "True",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        backend, password, sender, security = result.stdout.splitlines()
        self.assertEqual(backend, "django.core.mail.backends.smtp.EmailBackend")
        self.assertEqual(password, "abcdefghijklmnop")  # App Password spaces removed
        self.assertEqual(sender, "me@gmail.com")  # Gmail requires sending as the account
        self.assertEqual(security, "True False")

    def test_ssl_disables_tls(self):
        result = run_development_settings({"EMAIL_HOST": "smtp.gmail.com", "EMAIL_USE_SSL": "True", "EMAIL_USE_TLS": "True"})
        self.assertEqual(result.stdout.splitlines()[3], "False True")
