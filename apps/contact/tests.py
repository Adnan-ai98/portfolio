import time
from unittest import mock

from django.core import mail, signing
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.models import SiteSettings

from .forms import TOKEN_SALT
from .models import ContactMessage


def old_token(seconds_ago: int = 30) -> str:
    """A form token as if the form had been rendered `seconds_ago`."""
    with mock.patch("time.time", return_value=time.time() - seconds_ago):
        return signing.TimestampSigner(salt=TOKEN_SALT).sign("contact")


class ContactFormTests(TestCase):
    url = reverse("contact:submit")

    def payload(self, **overrides):
        data = {
            "name": "Jane Recruiter",
            "email": "jane@example.com",
            "subject": "Internship opportunity",
            "message": "Hi Adnan, we'd love to talk about an AI automation role.",
            "website": "",
            "form_token": old_token(),
        }
        data.update(overrides)
        return data

    def test_valid_submission_saved_and_redirects(self):
        response = self.client.post(self.url, self.payload(), REMOTE_ADDR="10.1.1.1")
        self.assertRedirects(response, "/#contact", fetch_redirect_response=False)
        message = ContactMessage.objects.get()
        self.assertEqual(message.email, "jane@example.com")
        self.assertFalse(message.is_read)
        self.assertEqual(message.ip_address, "10.1.1.1")
        follow = self.client.get("/")
        self.assertContains(follow, "Thanks for reaching out!")
        self.assertContains(follow, "alert--success")

    def test_htmx_submission_returns_partial(self):
        response = self.client.post(self.url, self.payload(), HTTP_HX_REQUEST="true")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="contact-form"')
        self.assertContains(response, "alert--success")
        self.assertNotContains(response, "<html")
        self.assertEqual(ContactMessage.objects.count(), 1)

    def test_invalid_submission_shows_errors(self):
        response = self.client.post(self.url, self.payload(email="not-an-email", message="short"))
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "field--error", status_code=400)
        self.assertEqual(ContactMessage.objects.count(), 0)

    def test_htmx_invalid_returns_errors_in_partial(self):
        response = self.client.post(self.url, self.payload(name=""), HTTP_HX_REQUEST="true")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "field--error")

    def test_honeypot_silently_drops(self):
        response = self.client.post(self.url, self.payload(website="http://spam.example"), HTTP_HX_REQUEST="true")
        self.assertContains(response, "alert--success")
        self.assertEqual(ContactMessage.objects.count(), 0)

    def test_too_fast_submission_dropped(self):
        token = signing.TimestampSigner(salt=TOKEN_SALT).sign("contact")
        self.client.post(self.url, self.payload(form_token=token))
        self.assertEqual(ContactMessage.objects.count(), 0)

    def test_tampered_token_rejected(self):
        response = self.client.post(self.url, self.payload(form_token="bogus"), HTTP_HX_REQUEST="true")
        self.assertContains(response, "reload the page")
        self.assertEqual(ContactMessage.objects.count(), 0)

    @override_settings(CONTACT_RATE_LIMIT_PER_HOUR=2)
    def test_rate_limit_per_ip(self):
        for _ in range(2):
            self.client.post(self.url, self.payload(), REMOTE_ADDR="10.9.9.9")
        response = self.client.post(self.url, self.payload(), REMOTE_ADDR="10.9.9.9", HTTP_HX_REQUEST="true")
        self.assertContains(response, "several messages recently")
        self.assertEqual(ContactMessage.objects.count(), 2)

    def test_disabled_form(self):
        site = SiteSettings.load()
        site.contact_form_enabled = False
        site.save()
        self.assertEqual(self.client.post(self.url, self.payload()).status_code, 404)
        self.assertNotContains(self.client.get("/"), 'id="contact-form"')

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    @override_settings(CONTACT_NOTIFY_EMAIL="owner@example.com",
                       EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_notification_email_when_configured(self):
        self.client.post(self.url, self.payload())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])
        self.assertEqual(mail.outbox[0].reply_to, ["jane@example.com"])

    def test_no_email_without_configuration(self):
        self.client.post(self.url, self.payload())
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(ContactMessage.objects.count(), 1)

    def test_messages_never_rendered_publicly(self):
        ContactMessage.objects.create(name="A", email="a@example.com", subject="Private subject", message="secret body text")
        self.assertNotContains(self.client.get("/"), "secret body text")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   DEFAULT_FROM_EMAIL="portfolio@example.com", CONTACT_NOTIFY_EMAIL="")
class EmailNotificationTests(TestCase):
    url = reverse("contact:submit")

    def payload(self, **overrides):
        return ContactFormTests.payload(ContactFormTests(), **overrides)

    def set_recipient(self, email="adnan@example.com"):
        site = SiteSettings.load()
        site.contact_notify_email = email
        site.save()

    def test_email_sent_to_dashboard_recipient_with_reply_to(self):
        self.set_recipient()
        self.client.post(self.url, self.payload())
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["adnan@example.com"])
        self.assertEqual(email.reply_to, ["jane@example.com"])
        self.assertEqual(email.from_email, "portfolio@example.com")
        self.assertIn("Internship opportunity", email.subject)
        self.assertIn("we'd love to talk", email.body)
        message = ContactMessage.objects.get()
        self.assertIn(f"/admin-panel/messages/{message.pk}/", email.body)
        self.assertEqual(message.notification_status, ContactMessage.Notification.SENT)

    @override_settings(CONTACT_NOTIFY_EMAIL="env-fallback@example.com")
    def test_dashboard_recipient_overrides_env_and_env_is_fallback(self):
        self.client.post(self.url, self.payload())
        self.assertEqual(mail.outbox[-1].to, ["env-fallback@example.com"])
        self.set_recipient("dashboard@example.com")
        self.client.post(self.url, self.payload())
        self.assertEqual(mail.outbox[-1].to, ["dashboard@example.com"])

    def test_no_recipient_means_stored_only(self):
        self.client.post(self.url, self.payload())
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(ContactMessage.objects.get().notification_status, ContactMessage.Notification.SKIPPED)

    def test_email_failure_keeps_message_and_visitor_sees_success(self):
        import smtplib

        self.set_recipient()
        failure = smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")
        with mock.patch("django.core.mail.EmailMessage.send", side_effect=failure):
            htmx = self.client.post(self.url, self.payload(), HTTP_HX_REQUEST="true")
            normal = self.client.post(self.url, self.payload(subject="Second message"))
        self.assertContains(htmx, "alert--success")
        self.assertRedirects(normal, "/#contact", fetch_redirect_response=False)
        self.assertEqual(ContactMessage.objects.count(), 2)
        for message in ContactMessage.objects.all():
            self.assertEqual(message.notification_status, ContactMessage.Notification.FAILED)
            self.assertIn("SMTPAuthenticationError", message.notification_error)

    def test_network_failure_keeps_message(self):
        self.set_recipient()
        with mock.patch("django.core.mail.EmailMessage.send", side_effect=OSError("Network is unreachable")):
            self.client.post(self.url, self.payload())
        message = ContactMessage.objects.get()
        self.assertEqual(message.subject, "Internship opportunity")
        self.assertEqual(message.notification_status, ContactMessage.Notification.FAILED)

    def test_email_configuration_never_exposes_password(self):
        from .services import email_configuration

        with self.settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="smtp.gmail.com",
                           EMAIL_HOST_USER="me@gmail.com", EMAIL_HOST_PASSWORD="abcdefghijklmnop"):
            config = email_configuration()
        self.assertEqual(config["mode"], "smtp")
        self.assertTrue(config["password_set"])
        self.assertTrue(config["ready"])
        self.assertNotIn("abcdefghijklmnop", str(config))
