"""Portfolio content: skills, experience, education, certifications, social links, projects."""

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from apps.core.embeds import build_embed_url, parse_video_url
from apps.core.models import MediaAsset, media_fk
from apps.core.text import MARKDOWN_HELP
from apps.core.validators import http_url_validator, validate_social_url


def http_url_field(verbose_name: str, **kwargs):
    return models.URLField(verbose_name, blank=True, max_length=500, validators=[http_url_validator], **kwargs)


class OrderedContent(models.Model):
    order = models.PositiveIntegerField("display order", default=0, help_text="Lower numbers appear first.")
    is_sample = models.BooleanField(default=False, editable=False)

    class Meta:
        abstract = True


def _date_check(name: str):
    return models.CheckConstraint(
        condition=Q(start_date__isnull=True) | Q(end_date__isnull=True) | Q(end_date__gte=F("start_date")),
        name=name,
    )


def _clean_dates(obj, allow_future_end_when_current: bool):
    errors = {}
    if obj.start_date and obj.end_date and obj.end_date < obj.start_date:
        errors["end_date"] = "End date cannot be before the start date."
    if obj.is_current and obj.end_date and not allow_future_end_when_current:
        errors["end_date"] = "Leave the end date empty for a current role, or untick “current”."
    if errors:
        raise ValidationError(errors)


# --------------------------------------------------------------------------
# Technologies (shared tags for projects and experience)
# --------------------------------------------------------------------------
class Technology(models.Model):
    name = models.CharField(max_length=60)
    slug = models.SlugField(max_length=70, unique=True)

    class Meta:
        ordering = (Lower("name"),)
        verbose_name_plural = "technologies"
        constraints = [models.UniqueConstraint(Lower("name"), name="technology_name_ci_unique")]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def from_text(cls, text: str) -> list["Technology"]:
        """Parse 'Python, Django, LangChain' into Technology rows (case-insensitive reuse)."""
        names, seen = [], set()
        for raw in (text or "").replace("\n", ",").split(","):
            name = " ".join(raw.split())[:60]
            if name and name.lower() not in seen:
                seen.add(name.lower())
                names.append(name)
        result = []
        for name in names:
            tech = cls.objects.filter(name__iexact=name).first()
            if tech is None:
                base = slugify(name) or "tech"
                slug, n = base, 2
                while cls.objects.filter(slug=slug).exists():
                    slug, n = f"{base}-{n}", n + 1
                tech = cls.objects.create(name=name, slug=slug)
            result.append(tech)
        return result

    @staticmethod
    def to_text(technologies) -> str:
        return ", ".join(t.name for t in technologies)


# --------------------------------------------------------------------------
# Skills
# --------------------------------------------------------------------------
class SkillCategory(OrderedContent):
    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=200, blank=True)
    is_visible = models.BooleanField("visible", default=True)

    class Meta:
        ordering = ("order", "pk")
        verbose_name_plural = "skill categories"

    def __str__(self) -> str:
        return self.name

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:skillcategory_edit", args=[self.pk])


class Skill(OrderedContent):
    category = models.ForeignKey(SkillCategory, on_delete=models.CASCADE, related_name="skills")
    name = models.CharField(max_length=80)
    proficiency = models.PositiveSmallIntegerField(
        "proficiency (%)", null=True, blank=True, validators=[MaxValueValidator(100)],
        help_text="Optional 0–100. Only shown if enabled in Settings. Leave empty if unsure.",
    )
    is_visible = models.BooleanField("visible", default=True)

    class Meta:
        ordering = ("category__order", "order", "pk")
        constraints = [
            models.UniqueConstraint("category", Lower("name"), name="skill_name_per_category_ci_unique",
                                    violation_error_message="This category already has a skill with that name."),
        ]

    def __str__(self) -> str:
        return self.name

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:skill_edit", args=[self.pk])


# --------------------------------------------------------------------------
# Experience
# --------------------------------------------------------------------------
class Experience(OrderedContent):
    class EmploymentType(models.TextChoices):
        FULL_TIME = "full_time", "Full-time"
        PART_TIME = "part_time", "Part-time"
        INTERNSHIP = "internship", "Internship"
        CONTRACT = "contract", "Contract"
        FREELANCE = "freelance", "Freelance"
        VOLUNTEER = "volunteer", "Volunteer"
        OTHER = "other", "Other"

    company = models.CharField(max_length=120)
    company_url = http_url_field("company website")
    role = models.CharField("role / title", max_length=120)
    employment_type = models.CharField(max_length=20, choices=EmploymentType.choices, default=EmploymentType.INTERNSHIP)
    location = models.CharField(max_length=120, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField("current role", default=False)
    description = models.TextField(blank=True, help_text=MARKDOWN_HELP)
    technologies = models.ManyToManyField(Technology, blank=True, related_name="experiences")
    is_published = models.BooleanField("visible", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("order", "-start_date", "pk")
        constraints = [_date_check("experience_dates_ordered")]
        indexes = [models.Index(fields=["is_published", "order"], name="experience_pub_order_idx")]

    def __str__(self) -> str:
        return f"{self.role} · {self.company}"

    def clean(self):
        _clean_dates(self, allow_future_end_when_current=False)

    @property
    def status_label(self) -> str:
        return "Current" if self.is_current else "Completed"

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:experience_edit", args=[self.pk])


# --------------------------------------------------------------------------
# Education
# --------------------------------------------------------------------------
class Education(OrderedContent):
    institution = models.CharField(max_length=160)
    institution_url = http_url_field("institution website")
    degree = models.CharField(max_length=160)
    field_of_study = models.CharField(max_length=160, blank=True)
    location = models.CharField(max_length=120, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(
        null=True, blank=True, help_text="For studies in progress you can enter the expected end date."
    )
    is_current = models.BooleanField("in progress", default=False)
    grade = models.CharField("grade / CGPA", max_length=60, blank=True)
    description = models.TextField(blank=True, help_text=MARKDOWN_HELP)
    is_visible = models.BooleanField("visible", default=True)

    class Meta:
        ordering = ("order", "-start_date", "pk")
        verbose_name_plural = "education"
        constraints = [_date_check("education_dates_ordered")]

    def __str__(self) -> str:
        return f"{self.degree} · {self.institution}"

    def clean(self):
        _clean_dates(self, allow_future_end_when_current=True)

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:education_edit", args=[self.pk])


# --------------------------------------------------------------------------
# Certifications & achievements
# --------------------------------------------------------------------------
class Certification(OrderedContent):
    class Kind(models.TextChoices):
        CERTIFICATION = "certification", "Certification"
        COURSE = "course", "Course"
        ACHIEVEMENT = "achievement", "Achievement"
        AWARD = "award", "Award"

    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.CERTIFICATION)
    issuer = models.CharField("issuer / organisation", max_length=160, blank=True)
    issue_date = models.DateField(null=True, blank=True)
    credential_id = models.CharField(max_length=120, blank=True)
    credential_url = http_url_field("credential / verification URL")
    description = models.TextField(blank=True, max_length=1000, help_text=MARKDOWN_HELP)
    image = media_fk("badge or certificate image", "used_as_certification_image")
    is_visible = models.BooleanField("visible", default=True)

    class Meta:
        ordering = ("order", "-issue_date", "pk")
        verbose_name = "certification / achievement"
        verbose_name_plural = "certifications & achievements"

    def __str__(self) -> str:
        return self.title

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:certification_edit", args=[self.pk])


# --------------------------------------------------------------------------
# Social links
# --------------------------------------------------------------------------
class SocialLink(OrderedContent):
    class Platform(models.TextChoices):
        GITHUB = "github", "GitHub"
        LINKEDIN = "linkedin", "LinkedIn"
        X = "x", "X (Twitter)"
        EMAIL = "email", "Email"
        WEBSITE = "website", "Website"
        YOUTUBE = "youtube", "YouTube"
        KAGGLE = "kaggle", "Kaggle"
        HUGGINGFACE = "huggingface", "Hugging Face"
        MEDIUM = "medium", "Medium"
        GITLAB = "gitlab", "GitLab"
        INSTAGRAM = "instagram", "Instagram"
        FACEBOOK = "facebook", "Facebook"
        OTHER = "other", "Other"

    platform = models.CharField(max_length=20, choices=Platform.choices)
    label = models.CharField(max_length=60, blank=True, help_text="Optional. Defaults to the platform name.")
    url = models.CharField(
        "URL", max_length=500, validators=[validate_social_url],
        help_text="Full https:// link. For email use mailto:you@example.com (or just the address).",
    )
    icon = models.CharField(
        "icon override", max_length=40, blank=True,
        help_text="Optional Feather icon name (e.g. “globe”). Leave empty to use the platform icon.",
    )
    show_in_hero = models.BooleanField("show in hero", default=True)
    show_in_contact = models.BooleanField("show in contact section", default=True)
    is_visible = models.BooleanField("visible", default=True)

    class Meta:
        ordering = ("order", "pk")

    def __str__(self) -> str:
        return self.display_label

    @property
    def display_label(self) -> str:
        return self.label or self.get_platform_display()

    @property
    def is_external(self) -> bool:
        return not self.url.lower().startswith("mailto:")

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:sociallink_edit", args=[self.pk])


# --------------------------------------------------------------------------
# Projects
# --------------------------------------------------------------------------
class ProjectQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=Project.Status.PUBLISHED)


class Project(OrderedContent):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    class VideoType(models.TextChoices):
        NONE = "none", "No video"
        LOCAL = "local", "Uploaded MP4"
        EXTERNAL = "external", "YouTube / Vimeo link"

    title = models.CharField(max_length=150)
    slug = models.SlugField(
        max_length=160, unique=True, blank=True,
        help_text="Used in the address: /projects/<slug>/. Leave empty to generate from the title.",
    )
    summary = models.CharField("short summary", max_length=300, help_text="One or two sentences shown on cards.")
    # The three sections shown on the project page (all optional, Markdown).
    overview = models.TextField(
        "01. Overview", blank=True,
        help_text="What the project is, what it does, why it was built and its main purpose.",
    )
    problem_statement = models.TextField(
        "02. Problem statement", blank=True,
        help_text="The problem it addresses, why it was needed and what was difficult before.",
    )
    proposed_solution = models.TextField(
        "03. Proposed solution", blank=True,
        help_text="How it solves the problem, the approach taken and how it works at a high level.",
    )
    category = models.CharField(max_length=60, blank=True, help_text="e.g. Generative AI, Automation, Machine Learning")
    cover = media_fk("cover image", "used_as_project_cover")
    technologies = models.ManyToManyField(Technology, blank=True, related_name="projects")

    github_url = http_url_field("GitHub repository URL")
    live_url = http_url_field("live demo URL")
    case_study_url = http_url_field("extra link URL", help_text="Case study, write-up, paper or demo recording.")
    case_study_label = models.CharField("extra link label", max_length=40, blank=True, default="Case study")
    project_date = models.DateField(null=True, blank=True)

    video_type = models.CharField(max_length=10, choices=VideoType.choices, default=VideoType.NONE)
    video = models.ForeignKey(
        MediaAsset, on_delete=models.PROTECT, null=True, blank=True,
        related_name="used_as_project_video", verbose_name="video file",
        limit_choices_to={"kind": "video"},
    )
    video_poster = media_fk("video poster image", "used_as_video_poster")
    video_url = models.URLField(
        "YouTube / Vimeo URL", blank=True, max_length=500,
        help_text="Paste the normal video link. The embed is generated safely on the server.",
    )
    external_provider = models.CharField(max_length=10, blank=True, editable=False)
    external_video_id = models.CharField(max_length=40, blank=True, editable=False)
    external_hash = models.CharField(max_length=40, blank=True, editable=False)

    is_featured = models.BooleanField("featured", default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    published_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProjectQuerySet.as_manager()

    class Meta:
        ordering = ("order", "-project_date", "-created_at")
        indexes = [
            models.Index(fields=["status", "order"], name="project_status_order_idx"),
            models.Index(fields=["status", "is_featured"], name="project_status_featured_idx"),
        ]

    def __str__(self) -> str:
        return self.title

    # -- validation -------------------------------------------------------
    def clean(self):
        errors = {}
        if self.cover_id and self.cover.kind != MediaAsset.Kind.IMAGE:
            errors["cover"] = "The cover must be an image."
        if self.video_type == self.VideoType.LOCAL:
            pending_upload = getattr(self, "_pending_video_upload", False)
            if not pending_upload and (self.video_id is None or self.video.kind != MediaAsset.Kind.VIDEO):
                errors["video"] = "Choose or upload an MP4 video, or change the video type."
        elif self.video_type == self.VideoType.EXTERNAL:
            try:
                ref = parse_video_url(self.video_url)
            except ValidationError as exc:
                errors["video_url"] = exc.messages
            else:
                self.video_url = ref.canonical_url
                self.external_provider = ref.provider
                self.external_video_id = ref.video_id
                self.external_hash = ref.private_hash
        if errors:
            raise ValidationError(errors)

    # -- persistence ------------------------------------------------------
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._unique_slug()
        if self.status == self.Status.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()
        # Keep only the data that belongs to the selected video type. Media
        # files stay in the library; they are just no longer referenced here.
        if self.video_type != self.VideoType.EXTERNAL:
            self.external_provider = self.external_video_id = self.external_hash = ""
            self.video_url = ""
        if self.video_type != self.VideoType.LOCAL:
            self.video = None
            self.video_poster = None
        super().save(*args, **kwargs)

    def _unique_slug(self) -> str:
        base = (slugify(self.title) or "project")[:150]
        slug, n = base, 2
        while Project.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug, n = f"{base}-{n}", n + 1
        return slug

    # -- presentation -----------------------------------------------------
    @property
    def is_published(self) -> bool:
        return self.status == self.Status.PUBLISHED

    @property
    def has_video(self) -> bool:
        if self.video_type == self.VideoType.LOCAL:
            return self.video is not None
        if self.video_type == self.VideoType.EXTERNAL:
            return bool(self.video_embed_url)
        return False

    @property
    def video_embed_url(self) -> str:
        if self.video_type != self.VideoType.EXTERNAL:
            return ""
        return build_embed_url(self.external_provider, self.external_video_id, self.external_hash)

    def get_absolute_url(self) -> str:
        return reverse("portfolio:project_detail", args=[self.slug])

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:project_edit", args=[self.pk])

    SECTION_FIELDS = (
        ("overview", "01", "Overview"),
        ("problem_statement", "02", "Problem Statement"),
        ("proposed_solution", "03", "Proposed Solution"),
    )

    @property
    def detail_sections(self) -> list[dict]:
        """Non-empty description sections, in their fixed order."""
        sections = []
        for field, number, title in self.SECTION_FIELDS:
            text = getattr(self, field)
            if text and text.strip():
                anchor = field.replace("_", "-")
                sections.append({"field": field, "number": number, "title": title, "anchor": anchor, "text": text})
        return sections

    def media_assets(self) -> list[MediaAsset]:
        assets = [self.cover, self.video, self.video_poster]
        assets += [image.asset for image in self.images.select_related("asset")]
        text = " ".join(getattr(self, field) for field, _n, _t in self.SECTION_FIELDS)
        if "/" in text:  # images embedded in the description sections
            assets += [a for a in MediaAsset.objects.filter(kind=MediaAsset.Kind.IMAGE) if a.file.name in text]
        unique = {}
        for asset in assets:
            if asset is not None:
                unique.setdefault(asset.pk, asset)
        return list(unique.values())


class ProjectImage(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="images")
    asset = models.ForeignKey(
        MediaAsset, on_delete=models.PROTECT, related_name="used_as_project_screenshot",
        verbose_name="screenshot", limit_choices_to={"kind": "image"},
    )
    caption = models.CharField(max_length=200, blank=True)
    alt_text = models.CharField(max_length=250, blank=True, help_text="Describe what the screenshot shows.")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("order", "pk")

    def __str__(self) -> str:
        return f"Screenshot of {self.project}"

    @property
    def effective_alt(self) -> str:
        return self.alt_text or self.asset.alt_text or self.caption or f"Screenshot of {self.project.title}"

    def get_dashboard_url(self) -> str:
        return reverse("dashboard:project_edit", args=[self.project_id]) + "#screenshots"
