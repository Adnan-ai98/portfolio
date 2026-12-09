"""
Site-wide models: media library, owner profile, SEO/general settings,
appearance (theme) settings and public section configuration.
"""

import uuid
from dataclasses import dataclass
from urllib.parse import quote
from pathlib import Path

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from . import themes
from .text import MARKDOWN_HELP
from .validators import (
    WHATSAPP_FORMAT_HELP,
    http_url_validator,
    validate_hex_color,
    validate_link_target,
    validate_whatsapp_digits,
)


# --------------------------------------------------------------------------
# Singleton base
# --------------------------------------------------------------------------
class SingletonModel(models.Model):
    """A table that always holds exactly one row (pk=1)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):  # pragma: no cover - guarded
        raise RuntimeError(f"{type(self).__name__} cannot be deleted.")

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


# --------------------------------------------------------------------------
# Media library
# --------------------------------------------------------------------------
def _dated_name(folder: str, ext: str, sub: str = "") -> str:
    now = timezone.now()
    middle = f"{sub}/" if sub else ""
    return f"{folder}/{now:%Y/%m}/{middle}{uuid.uuid4().hex}{ext}"


def media_upload_to(instance, filename: str) -> str:
    return _dated_name(instance.folder, Path(filename).suffix.lower())


def thumbnail_upload_to(instance, filename: str) -> str:
    return _dated_name(instance.folder, ".webp", "thumbs")


# Text fields that may embed library images via Markdown: ![alt](/media/...).
TEXT_MEDIA_REFERENCES = [
    ("portfolio", "Project", ("overview", "problem_statement", "proposed_solution")),
    ("core", "Profile", ("about",)),
]


def text_reference_lookups(file_name: str):
    """(model, Q) pairs matching rows whose text embeds `file_name`."""
    from django.apps import apps
    from django.db.models import Q

    for app_label, model_name, fields in TEXT_MEDIA_REFERENCES:
        model = apps.get_model(app_label, model_name)
        condition = Q()
        for field in fields:
            condition |= Q(**{f"{field}__contains": file_name})
        yield model, fields, condition


@dataclass
class MediaUsage:
    label: str
    obj: object
    url: str | None


class MediaAsset(models.Model):
    class Kind(models.TextChoices):
        IMAGE = "image", "Image"
        VIDEO = "video", "Video"

    class Folder(models.TextChoices):
        PROFILE = "profile", "Profile"
        PROJECTS = "projects", "Projects"
        VIDEOS = "videos", "Videos"
        SITE = "site", "Site"

    file = models.FileField(upload_to=media_upload_to, max_length=255)
    thumbnail = models.FileField(upload_to=thumbnail_upload_to, max_length=255, blank=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    folder = models.CharField(max_length=20, choices=Folder.choices, default=Folder.PROJECTS)
    original_name = models.CharField("file name", max_length=255)
    title = models.CharField(max_length=200, blank=True)
    alt_text = models.CharField(
        max_length=300, blank=True,
        help_text="Describes the image for screen readers. Used when no other alt text is given.",
    )
    mime_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    is_sample = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-uploaded_at", "-pk")
        indexes = [
            models.Index(fields=["kind", "-uploaded_at"], name="media_kind_date_idx"),
            models.Index(fields=["original_name"], name="media_name_idx"),
        ]

    def __str__(self) -> str:
        return self.display_name

    @property
    def display_name(self) -> str:
        return self.title or self.original_name

    @property
    def is_image(self) -> bool:
        return self.kind == self.Kind.IMAGE

    @property
    def is_video(self) -> bool:
        return self.kind == self.Kind.VIDEO

    @property
    def url(self) -> str:
        return self.file.url if self.file else ""

    @property
    def thumb_url(self) -> str:
        if self.thumbnail:
            return self.thumbnail.url
        return self.url if self.is_image else ""

    @property
    def extension(self) -> str:
        return Path(self.file.name or self.original_name).suffix.lstrip(".").upper()

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:media_detail", args=[self.pk])

    def get_usages(self) -> list[MediaUsage]:
        """Every object that references this asset (via any ForeignKey)."""
        usages: list[MediaUsage] = []
        for rel in self._meta.related_objects:
            model = rel.related_model
            for obj in model._default_manager.filter(**{rel.field.name: self}):
                field_label = str(rel.field.verbose_name).capitalize()
                label = f"{model._meta.verbose_name.capitalize()} · {field_label}: {obj}"
                url = obj.get_dashboard_url() if hasattr(obj, "get_dashboard_url") else None
                usages.append(MediaUsage(label, obj, url))
        if self.file:
            for model, _fields, condition in text_reference_lookups(self.file.name):
                for obj in model._default_manager.filter(condition):
                    label = f"{model._meta.verbose_name.capitalize()} · image in text: {obj}"
                    url = obj.get_dashboard_url() if hasattr(obj, "get_dashboard_url") else None
                    usages.append(MediaUsage(label, obj, url))
        return usages

    @property
    def is_in_use(self) -> bool:
        for rel in self._meta.related_objects:
            if rel.related_model._default_manager.filter(**{rel.field.name: self}).exists():
                return True
        if self.file:
            for model, _fields, condition in text_reference_lookups(self.file.name):
                if model._default_manager.filter(condition).exists():
                    return True
        return False


def media_fk(verbose_name: str, related_name: str, kind_hint: str = "image", **kwargs):
    """ForeignKey to MediaAsset that blocks deleting media still in use."""
    return models.ForeignKey(
        MediaAsset,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name=related_name,
        verbose_name=verbose_name,
        limit_choices_to={"kind": kind_hint},
        **kwargs,
    )


# --------------------------------------------------------------------------
# Owner profile
# --------------------------------------------------------------------------
DEFAULT_ABOUT = """I'm an AI Engineer and AI Automation Developer based in Bahawalpur, Pakistan, currently completing a BS in Artificial Intelligence at The Islamia University of Bahawalpur.

My work sits where machine learning meets practical automation. I build LLM-powered tools, retrieval-augmented generation (RAG) pipelines and AI agents in Python, and I connect them to real workflows with **n8n**, **Make** and **REST APIs**. For my final-year project I'm building a no-code AutoML and deep learning platform.

I've also taught n8n to others, and I'm open to freelance projects and junior roles in AI automation and agentic development."""


class Profile(SingletonModel):
    full_name = models.CharField(max_length=120, default="Muhammad Adnan")
    logo_text = models.CharField(
        "logo text", max_length=6, default="MA",
        help_text="Initials or a short mark shown as the site logo (max 6 characters).",
    )
    title = models.CharField(
        "professional title", max_length=120, default="AI Engineer & AI Automation Developer"
    )
    headline = models.CharField(
        max_length=200,
        default="I build AI systems and automation workflows that turn repetitive work into reliable pipelines.",
    )
    intro = models.TextField(
        "short introduction", max_length=600, blank=True,
        default=(
            "I work with Python, LLMs, RAG and LangChain, and I design workflow "
            "automations with n8n, Make and REST APIs."
        ),
    )
    about = models.TextField("about text", blank=True, default=DEFAULT_ABOUT, help_text=MARKDOWN_HELP)

    profile_image = media_fk("profile image", "used_as_profile_image")
    show_image_in_hero = models.BooleanField("show profile image in hero", default=True)
    about_image = media_fk("about image", "used_as_about_image")

    location = models.CharField(max_length=120, blank=True, default="Bahawalpur, Pakistan")
    email = models.EmailField("contact email", blank=True)
    show_email = models.BooleanField("show email publicly", default=True)

    whatsapp_number = models.CharField(
        "WhatsApp number", max_length=20, blank=True, validators=[validate_whatsapp_digits],
        help_text=WHATSAPP_FORMAT_HELP + " Spaces, dashes and + are removed automatically.",
    )
    whatsapp_message = models.CharField(
        "WhatsApp pre-filled message", max_length=300, blank=True,
        default="Hi Adnan, I found your portfolio and would like to connect.",
        help_text="Optional. Appears in the visitor's WhatsApp chat box, ready to send.",
    )
    show_whatsapp = models.BooleanField("show WhatsApp button", default=True)

    availability_label = models.CharField(
        max_length=120, blank=True, default="Open to freelance projects and junior roles"
    )
    show_availability = models.BooleanField(
        default=True, help_text="Only enable this while the statement is accurate."
    )

    primary_cta_label = models.CharField("primary button label", max_length=40, blank=True, default="View my work")
    primary_cta_url = models.CharField(
        "primary button link", max_length=300, blank=True, default="#projects",
        validators=[validate_link_target],
        help_text="#section (e.g. #projects), /resume/, mailto:… or https://…",
    )
    secondary_cta_label = models.CharField("secondary button label", max_length=40, blank=True, default="Get in touch")
    secondary_cta_url = models.CharField(
        "secondary button link", max_length=300, blank=True, default="#contact",
        validators=[validate_link_target],
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "profile"

    def __str__(self) -> str:
        return self.full_name

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:profile")

    @property
    def whatsapp_url(self) -> str:
        """Official click-to-chat link: https://wa.me/<digits>?text=<encoded message>."""
        if not self.whatsapp_number:
            return ""
        url = f"https://wa.me/{self.whatsapp_number}"
        if self.whatsapp_message.strip():
            url += "?text=" + quote(self.whatsapp_message.strip(), safe="")
        return url

    @property
    def whatsapp_display(self) -> str:
        return f"+{self.whatsapp_number}" if self.whatsapp_number else ""

    @property
    def whatsapp_available(self) -> bool:
        return self.show_whatsapp and bool(self.whatsapp_number)


# --------------------------------------------------------------------------
# SEO + general settings
# --------------------------------------------------------------------------
def resume_upload_to(instance, filename: str) -> str:
    return f"resume/{timezone.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.pdf"


class SiteSettings(SingletonModel):
    # SEO
    site_title = models.CharField(
        max_length=120, default="Muhammad Adnan — AI Engineer & AI Automation Developer"
    )
    meta_description = models.CharField(
        max_length=300, blank=True,
        default=(
            "Portfolio of Muhammad Adnan, an AI Engineer and AI Automation Developer "
            "working with Python, LLMs, RAG, LangChain, n8n and REST APIs."
        ),
        help_text="Shown in search results. Aim for 120–160 characters.",
    )
    meta_keywords = models.CharField(max_length=300, blank=True, help_text="Optional, comma-separated.")
    canonical_url = models.URLField(
        "canonical site URL", blank=True, validators=[http_url_validator],
        help_text="Your public address, e.g. https://adnan.dev. Used for sitemap and sharing links.",
    )
    favicon = media_fk("favicon", "used_as_favicon", help_text="Square PNG, at least 64×64.")
    og_image = media_fk(
        "social sharing image", "used_as_og_image",
        help_text="Shown when the site is shared on social media (1200×630 recommended).",
    )
    twitter_handle = models.CharField(
        "X / Twitter handle", max_length=16, blank=True,
        validators=[RegexValidator(r"^@?[A-Za-z0-9_]{1,15}$", "Enter a valid handle, e.g. @username.")],
    )

    # General
    footer_text = models.CharField(max_length=200, blank=True, default="Designed and built with Django.")
    show_skill_proficiency = models.BooleanField(
        default=False, help_text="Show proficiency bars for skills that have a value set."
    )
    contact_form_enabled = models.BooleanField(default=True)
    contact_notify_email = models.EmailField(
        "send new messages to", blank=True,
        help_text="Each new contact message is emailed here (with the visitor as reply-to). "
                  "Requires SMTP settings in the server environment — see README. "
                  "Leave empty to only keep messages in the dashboard.",
    )
    contact_success_message = models.CharField(
        max_length=300,
        default="Thanks for reaching out! Your message has been received and I'll reply as soon as I can.",
    )
    projects_visible_initially = models.PositiveSmallIntegerField(
        "projects shown before “Show more”", default=6,
        validators=[MinValueValidator(1), MaxValueValidator(60)],
    )
    show_sample_badges = models.BooleanField(
        "label sample content publicly", default=True,
        help_text="Shows a small “Sample” tag on placeholder items until you replace them.",
    )

    # Resume
    resume = models.FileField(upload_to=resume_upload_to, blank=True, max_length=255)
    resume_original_name = models.CharField(max_length=255, blank=True)
    resume_uploaded_at = models.DateTimeField(null=True, blank=True)
    resume_size = models.PositiveBigIntegerField(default=0)
    show_resume = models.BooleanField("show resume download button", default=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"

    def __str__(self) -> str:
        return "Site settings"

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:seo")

    @property
    def has_resume(self) -> bool:
        return bool(self.resume) and self.resume.storage.exists(self.resume.name)

    @property
    def resume_available(self) -> bool:
        return self.show_resume and self.has_resume


# --------------------------------------------------------------------------
# Appearance
# --------------------------------------------------------------------------
def color_field(default: str, label: str):
    return models.CharField(label, max_length=7, default=default, validators=[validate_hex_color])


class AppearanceSettings(SingletonModel):
    class Mode(models.TextChoices):
        DARK = "dark", "Dark"
        LIGHT = "light", "Light"
        SYSTEM = "system", "Follow visitor's system setting"

    class Font(models.TextChoices):
        INTER = "inter", "Inter (default)"
        SYSTEM = "system", "System UI"
        SERIF = "serif", "Serif (Georgia)"
        MONO = "mono", "Monospace (JetBrains Mono)"

    class NavStyle(models.TextChoices):
        MINIMAL = "minimal", "Transparent, divider appears on scroll"
        SOLID = "solid", "Solid bar"
        BORDERED = "bordered", "Always show divider line"

    default_mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.DARK)
    allow_visitor_toggle = models.BooleanField(
        "let visitors switch dark/light", default=True,
        help_text="Visitors' choice is stored in their own browser and never changes these settings.",
    )

    dark_bg = color_field("#0a192f", "background")
    dark_surface = color_field("#112240", "surface / cards")
    dark_text = color_field("#e6f1ff", "primary text")
    dark_text_secondary = color_field("#a8b2d1", "secondary text")
    dark_border = color_field("#233554", "muted / border")
    dark_accent = color_field("#64ffda", "accent")

    light_bg = color_field("#f8fafc", "background")
    light_surface = color_field("#ffffff", "surface / cards")
    light_text = color_field("#0f172a", "primary text")
    light_text_secondary = color_field("#334155", "secondary text")
    light_border = color_field("#d6dee8", "muted / border")
    light_accent = color_field("#0d7c66", "accent")

    font_family = models.CharField(max_length=10, choices=Font.choices, default=Font.INTER)
    content_width = models.PositiveSmallIntegerField(
        "content width (px)", default=1120,
        validators=[MinValueValidator(640), MaxValueValidator(1400)],
        help_text="Maximum width of the main content column (640–1400).",
    )
    nav_style = models.CharField(
        "navigation bar style", max_length=10, choices=NavStyle.choices, default=NavStyle.MINIMAL
    )
    border_radius = models.PositiveSmallIntegerField(
        "corner radius (px)", default=6, validators=[MaxValueValidator(24)]
    )
    enable_animations = models.BooleanField(
        "scroll reveal animations", default=True,
        help_text="Subtle fade-in as sections scroll into view. Always off for visitors who prefer reduced motion.",
    )
    enable_hover_effects = models.BooleanField("card hover effects", default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "appearance settings"
        verbose_name_plural = "appearance settings"

    def __str__(self) -> str:
        return "Appearance"

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:appearance")

    def colors(self, mode: str) -> dict[str, str]:
        return {key: getattr(self, f"{mode}_{key}").lower() for key in themes.COLOR_KEYS}

    def palette(self, mode: str) -> dict[str, str]:
        return themes.build_palette(self.colors(mode), mode)

    def css(self) -> str:
        """CSS custom properties. All inputs are validated hex/ints/choices."""

        def block(selector: str, values: dict[str, str]) -> str:
            body = ";".join(f"{k}:{v}" for k, v in values.items())
            return f"{selector}{{{body}}}"

        base = {
            "--font-sans": themes.FONT_STACKS[self.font_family],
            "--content-width": f"{self.content_width}px",
            "--radius": f"{self.border_radius}px",
            "--radius-sm": f"{max(0, round(self.border_radius * 0.66))}px",
        }
        default = "light" if self.default_mode == self.Mode.LIGHT else "dark"
        return "\n".join(
            [
                block(":root", {**self.palette(default), **base}),
                block('[data-theme="dark"]', self.palette("dark")),
                block('[data-theme="light"]', self.palette("light")),
            ]
        )

    def reset_to_defaults(self) -> None:
        for field in self._meta.concrete_fields:
            if field.name in {"id", "updated_at"}:
                continue
            setattr(self, field.attname, field.get_default())


# --------------------------------------------------------------------------
# Public sections
# --------------------------------------------------------------------------
class Section(models.Model):
    class Key(models.TextChoices):
        HERO = "hero", "Hero / introduction"
        ABOUT = "about", "About"
        EXPERIENCE = "experience", "Experience"
        SKILLS = "skills", "Skills"
        PROJECTS = "projects", "Projects"
        EDUCATION = "education", "Education"
        CERTIFICATIONS = "certifications", "Certifications & achievements"
        CONTACT = "contact", "Contact"

    DEFAULTS = [
        # key, nav label, heading, intro
        ("hero", "Home", "Introduction", ""),
        ("about", "About", "About me", ""),
        ("experience", "Experience", "Experience", "Internships and roles where I've built and shipped AI work."),
        ("skills", "Skills", "Skills & technologies", "The tools I use to design, build and automate."),
        ("projects", "Projects", "Selected projects", "A selection of things I've built. Open any project for details, screenshots and demos."),
        ("education", "Education", "Education", ""),
        ("certifications", "Certifications", "Certifications & achievements", ""),
        ("contact", "Contact", "Get in touch", "Have a project in mind or a role to discuss? Send a message and I'll get back to you."),
    ]

    key = models.CharField(max_length=20, choices=Key.choices, unique=True)
    nav_label = models.CharField("navigation label", max_length=40)
    heading = models.CharField(max_length=120)
    intro = models.TextField("short introduction", max_length=500, blank=True)
    is_enabled = models.BooleanField("visible", default=True)
    show_in_nav = models.BooleanField("show in navigation", default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("order", "pk")

    def __str__(self) -> str:
        return self.get_key_display()

    @property
    def is_hero(self) -> bool:
        return self.key == self.Key.HERO

    @classmethod
    def ensure_defaults(cls) -> None:
        existing = set(cls.objects.values_list("key", flat=True))
        missing = [
            cls(key=key, nav_label=nav, heading=heading, intro=intro, order=index)
            for index, (key, nav, heading, intro) in enumerate(cls.DEFAULTS)
            if key not in existing
        ]
        if missing:
            cls.objects.bulk_create(missing, ignore_conflicts=True)
