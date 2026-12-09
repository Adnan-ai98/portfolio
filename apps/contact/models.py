from django.db import models
from django.urls import reverse


class ContactMessage(models.Model):
    class Notification(models.TextChoices):
        SKIPPED = "skipped", "Not emailed (no recipient set)"
        SENT = "sent", "Email notification sent"
        FAILED = "failed", "Email notification failed"

    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=200)
    message = models.TextField(max_length=5000)
    is_read = models.BooleanField("read", default=False)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    notification_status = models.CharField(
        max_length=10, choices=Notification.choices, default=Notification.SKIPPED
    )
    notification_error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["is_read", "-created_at"], name="contact_read_created_idx")]

    def __str__(self) -> str:
        return f"{self.subject} — {self.name}"

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:message_detail", args=[self.pk])
