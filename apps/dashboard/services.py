"""Dashboard services: statistics, setup checklist and SQLite backup."""

import sqlite3
from pathlib import Path

from django.db import connection
from django.db.models import Sum
from django.urls import reverse

from apps.contact.models import ContactMessage
from apps.core.models import MediaAsset
from apps.core.site import get_site_bundle
from apps.portfolio.models import Certification, Education, Experience, Project, Skill
from apps.portfolio.sample_content import sample_counts


def overview_stats() -> dict:
    projects = Project.objects.all()
    return {
        "projects_total": projects.count(),
        "projects_published": projects.filter(status=Project.Status.PUBLISHED).count(),
        "projects_draft": projects.filter(status=Project.Status.DRAFT).count(),
        "experience": Experience.objects.count(),
        "skills": Skill.objects.count(),
        "education": Education.objects.count(),
        "certifications": Certification.objects.count(),
        "messages_unread": ContactMessage.objects.filter(is_read=False).count(),
        "messages_total": ContactMessage.objects.count(),
        "media_count": MediaAsset.objects.count(),
        "media_bytes": MediaAsset.objects.aggregate(total=Sum("size"))["total"] or 0,
    }


def setup_checklist(request) -> list[dict]:
    """Real, data-derived to-do items for getting the site ready to publish."""
    bundle = get_site_bundle(request)
    profile, site = bundle.profile, bundle.settings
    samples = sum(sample_counts().values())
    return [
        {"done": bool(profile.email), "label": "Add your contact email", "url": reverse("dashboard:profile")},
        {"done": bool(profile.profile_image_id), "label": "Upload a profile photo (optional)", "url": reverse("dashboard:profile")},
        {"done": site.has_resume, "label": "Upload your resume (PDF)", "url": reverse("dashboard:resume")},
        {"done": samples == 0, "label": f"Review or replace sample content ({samples} item{'s' if samples != 1 else ''} left)",
         "url": reverse("dashboard:settings") + "#sample-content"},
        {"done": bool(site.canonical_url), "label": "Set your public site URL (SEO)", "url": reverse("dashboard:seo")},
        {"done": bool(site.og_image_id), "label": "Add a social sharing image (SEO)", "url": reverse("dashboard:seo")},
    ]


def sqlite_backup_bytes() -> bytes:
    """
    Consistent snapshot of the live SQLite database using SQLite's online
    backup API. The active database file is never modified or replaced.
    """
    target = sqlite3.connect(":memory:")
    try:
        if connection.is_in_memory_db():
            # Test databases live in memory; copy through Django's own connection.
            connection.ensure_connection()
            connection.connection.backup(target)
        else:
            # Separate read-only connection: never touches the live DB's state.
            path = Path(connection.settings_dict["NAME"]).resolve()
            source = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=20)
            try:
                source.backup(target)
            finally:
                source.close()
        return target.serialize()
    finally:
        target.close()
