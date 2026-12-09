"""
Contact message handling.

Order of operations is deliberate: the message is saved to SQLite FIRST, then
an email notification is attempted. Email problems (no SMTP, wrong password,
network down) are recorded on the message and logged — they never lose the
message and never change what the visitor sees.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.urls import reverse
from django.utils import timezone

from apps.core.security import get_client_ip
from apps.core.site import get_site_bundle

from .models import ContactMessage

logger = logging.getLogger(__name__)

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"


def is_rate_limited(ip: str | None) -> bool:
    if not ip:
        return False
    since = timezone.now() - timedelta(hours=1)
    recent = ContactMessage.objects.filter(ip_address=ip, created_at__gte=since).count()
    return recent >= settings.CONTACT_RATE_LIMIT_PER_HOUR


def notification_recipient(site_settings=None) -> str:
    """Dashboard setting first, then the CONTACT_NOTIFY_EMAIL environment variable."""
    if site_settings is None:
        site_settings = get_site_bundle().settings
    return (site_settings.contact_notify_email or settings.CONTACT_NOTIFY_EMAIL or "").strip()


def save_message(form, request) -> ContactMessage:
    message = form.save(commit=False)
    message.ip_address = get_client_ip(request)
    message.user_agent = request.META.get("HTTP_USER_AGENT", "")[:300]
    message.save()  # 1) persist first — nothing below can lose it
    notify_owner(message, request)  # 2) best-effort email
    return message


def _notification_email(message: ContactMessage, recipient: str, request=None) -> EmailMessage:
    link = reverse("dashboard:message_detail", args=[message.pk])
    if request is not None:
        link = request.build_absolute_uri(link)
    body = (
        "You have a new message from your portfolio contact form.\n\n"
        f"From:    {message.name} <{message.email}>\n"
        f"Subject: {message.subject}\n"
        f"Sent:    {timezone.localtime(message.created_at):%d %b %Y, %H:%M}\n\n"
        f"{message.message}\n\n"
        "—\n"
        f"Reply to this email to answer {message.name} directly.\n"
        f"View it in your dashboard: {link}\n"
    )
    return EmailMessage(
        subject=f"[Portfolio] {message.subject}"[:200],
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
        reply_to=[message.email],  # "Reply" goes to the visitor
    )


def notify_owner(message: ContactMessage, request=None) -> str:
    """Try to email the owner; record and return the outcome."""
    recipient = notification_recipient()
    if not recipient:
        message.notification_status = ContactMessage.Notification.SKIPPED
        message.notification_error = ""
    else:
        try:
            _notification_email(message, recipient, request).send(fail_silently=False)
        except Exception as exc:  # SMTP/auth/network errors must not break the request
            logger.exception("Contact notification email failed for message %s", message.pk)
            message.notification_status = ContactMessage.Notification.FAILED
            message.notification_error = f"{type(exc).__name__}: {exc}"[:300]
        else:
            message.notification_status = ContactMessage.Notification.SENT
            message.notification_error = ""
    message.save(update_fields=["notification_status", "notification_error"])
    return message.notification_status


def email_configuration() -> dict:
    """What the dashboard may show about email setup. Never includes the password."""
    backend = settings.EMAIL_BACKEND
    if backend == SMTP_BACKEND:
        mode = "smtp"
    elif backend.endswith("console.EmailBackend"):
        mode = "console"
    else:
        mode = "other"
    security = "SSL" if settings.EMAIL_USE_SSL else ("STARTTLS" if settings.EMAIL_USE_TLS else "none")
    return {
        "mode": mode,
        "backend": backend.rsplit(".", 2)[-2] if "." in backend else backend,
        "host": settings.EMAIL_HOST,
        "port": settings.EMAIL_PORT,
        "security": security,
        "username": settings.EMAIL_HOST_USER,
        "password_set": bool(settings.EMAIL_HOST_PASSWORD),
        "from_email": settings.DEFAULT_FROM_EMAIL,
        "ready": mode != "smtp" or bool(settings.EMAIL_HOST and settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD),
    }


def send_test_email(recipient: str) -> None:
    """Raises on failure so the dashboard can show the reason."""
    connection = get_connection(fail_silently=False)
    EmailMessage(
        subject="[Portfolio] Test email",
        body=(
            "This is a test from your portfolio dashboard.\n\n"
            "If you can read this, contact form notifications will reach this inbox."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
        connection=connection,
    ).send()
