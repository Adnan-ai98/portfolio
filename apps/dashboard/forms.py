"""Forms for the custom CMS. All validation happens server-side."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.forms import inlineformset_factory, modelformset_factory
from django.template.defaultfilters import filesizeformat

from apps.core import themes
from apps.core.media import create_media_asset
from apps.core.models import AppearanceSettings, MediaAsset, Profile, Section, SiteSettings
from apps.core.validators import (
    IMAGE_ACCEPT,
    IMAGE_EXTENSIONS,
    PDF_ACCEPT,
    VIDEO_ACCEPT,
    validate_image_upload,
    validate_pdf_upload,
    normalize_whatsapp_number,
    validate_video_upload,
)
from apps.portfolio.models import (
    Certification,
    Education,
    Experience,
    Project,
    ProjectImage,
    Skill,
    SkillCategory,
    SocialLink,
    Technology,
)

DATE_WIDGET = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


# --------------------------------------------------------------------------
# Login
# --------------------------------------------------------------------------
class StaffAuthenticationForm(AuthenticationForm):
    """Dashboard login: only active staff accounts may sign in."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "not_staff": "This account does not have access to the dashboard.",
    }

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {"autocomplete": "username", "autofocus": True, "spellcheck": "false"}
        )
        self.fields["password"].widget.attrs.update({"autocomplete": "current-password"})

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise forms.ValidationError(self.error_messages["not_staff"], code="not_staff")


class DashboardPasswordChangeForm(PasswordChangeForm):
    pass


# --------------------------------------------------------------------------
# Building blocks
# --------------------------------------------------------------------------
class MediaSelect(forms.Select):
    """<select> of media assets; each option carries its thumbnail URL for live preview."""

    def __init__(self, kind: str = "image", attrs=None):
        super().__init__(attrs={**(attrs or {}), "data-media-select": kind})
        self.kind = kind

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        instance = getattr(value, "instance", None)
        if instance is not None:
            option["attrs"]["data-preview"] = instance.thumb_url if instance.is_image else instance.url
        return option


class RichTextArea(forms.Textarea):
    """Markdown textarea enhanced in the dashboard with a formatting toolbar + preview (rich-editor.js)."""

    def __init__(self, attrs=None):
        super().__init__(attrs={"rows": 10, "data-rich-editor": "", "spellcheck": "true", **(attrs or {})})


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    """Accepts several files; each one is validated individually."""

    def __init__(self, *args, max_files: int = 20, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput())
        kwargs.setdefault("required", False)
        self.max_files = max_files
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        files = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        if len(files) > self.max_files:
            raise forms.ValidationError(f"Upload at most {self.max_files} files at a time.")
        return [single(f, initial) for f in files if f]


class CmsFormMixin:
    """Fieldset support + clearing the sample flag once the owner saves an item."""

    fieldsets: list[tuple[str, str, list[str]]] | None = None

    def get_fieldsets(self):
        if not self.fieldsets:
            names = [n for n in self.fields if not n.endswith("_upload")]
            return [("", "", [self[n] for n in names])]
        result = []
        for title, description, names in self.fieldsets:
            bound = [self[n] for n in names if n in self.fields]
            if bound:
                result.append((title, description, bound))
        return result

    def mark_reviewed(self, instance):
        if hasattr(instance, "is_sample"):
            instance.is_sample = False


class MediaPickerMixin:
    """
    Pair each media ForeignKey with an "upload new file" field.
    Choosing from the library reuses an existing asset; uploading creates one.
    """

    media_fields: dict[str, tuple[str, str]] = {}  # field -> (kind, folder)

    def setup_media_fields(self):
        for name, (kind, _folder) in self.media_fields.items():
            if name not in self.fields:
                continue
            field = self.fields[name]
            field.widget = MediaSelect(kind=kind)
            field.queryset = MediaAsset.objects.filter(kind=kind).order_by("-uploaded_at")
            field.required = False
            field.empty_label = "— None —"
            field.label_from_instance = lambda a: f"{a.display_name} · {a.extension} · {filesizeformat(a.size)}"
            is_image = kind == MediaAsset.Kind.IMAGE
            self.fields[f"{name}_upload"] = forms.FileField(
                required=False,
                label=f"…or upload a new {'image' if is_image else 'MP4 video'}",
                validators=[validate_image_upload if is_image else validate_video_upload],
                widget=forms.FileInput(attrs={
                    "accept": IMAGE_ACCEPT if is_image else VIDEO_ACCEPT,
                    "data-upload-for": name,
                }),
                help_text="JPG, PNG or WEBP." if is_image else "MP4 only.",
            )

    def save_media_fields(self, instance, alt_text: str = ""):
        for name, (kind, folder) in self.media_fields.items():
            upload = self.cleaned_data.get(f"{name}_upload")
            if upload:
                asset = create_media_asset(upload, kind, folder, alt_text=alt_text)
                setattr(instance, name, asset)


class TechnologiesMixin:
    """Comma-separated technologies input mapped to the shared Technology tags."""

    def setup_technologies(self):
        self.fields["technologies_text"] = forms.CharField(
            label="Technologies", required=False, max_length=600,
            help_text="Comma-separated, e.g. Python, LangChain, n8n. Existing tags are reused.",
            widget=forms.TextInput(attrs={"list": "technology-suggestions", "autocomplete": "off"}),
        )
        if self.instance.pk:
            self.initial["technologies_text"] = Technology.to_text(self.instance.technologies.all())

    def save_technologies(self, instance):
        instance.technologies.set(Technology.from_text(self.cleaned_data.get("technologies_text", "")))


class CmsModelForm(CmsFormMixin, MediaPickerMixin, forms.ModelForm):
    """Base for content forms: media pickers, fieldsets, sample-flag clearing."""

    alt_text_field: str | None = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_media_fields()
        if hasattr(self, "setup_technologies"):
            self.setup_technologies()

    def save(self, commit=True):
        instance = super().save(commit=False)
        self.mark_reviewed(instance)
        alt = getattr(instance, self.alt_text_field, "") if self.alt_text_field else ""
        self.save_media_fields(instance, alt_text=str(alt or ""))
        if commit:
            instance.save()
            self.save_m2m()
            if hasattr(self, "save_technologies"):
                self.save_technologies(instance)
        return instance


# --------------------------------------------------------------------------
# Profile & about
# --------------------------------------------------------------------------
class ProfileForm(CmsModelForm):
    media_fields = {"profile_image": ("image", MediaAsset.Folder.PROFILE)}
    alt_text_field = "full_name"
    fieldsets = [
        ("Identity", "", ["full_name", "logo_text", "title"]),
        ("Hero", "The first thing visitors see.", ["headline", "intro", "profile_image", "show_image_in_hero"]),
        ("Availability", "Only show this while it is accurate.", ["availability_label", "show_availability"]),
        ("Call-to-action buttons", "Leave a label empty to hide that button.",
         ["primary_cta_label", "primary_cta_url", "secondary_cta_label", "secondary_cta_url"]),
        ("Contact details", "Shown in the Contact section. GitHub, LinkedIn and other profiles are managed under Social links.",
         ["email", "show_email", "location"]),
        ("WhatsApp", "Adds a “Chat on WhatsApp” button to the Contact section. Hidden automatically when no number is set.",
         ["whatsapp_number", "whatsapp_message", "show_whatsapp"]),
    ]

    class Meta:
        model = Profile
        fields = [
            "full_name", "logo_text", "title", "headline", "intro", "profile_image", "show_image_in_hero",
            "availability_label", "show_availability", "primary_cta_label", "primary_cta_url",
            "secondary_cta_label", "secondary_cta_url", "email", "show_email", "location",
            "whatsapp_number", "whatsapp_message", "show_whatsapp",
        ]
        widgets = {
            "intro": forms.Textarea(attrs={"rows": 3}),
            "whatsapp_number": forms.TextInput(attrs={
                "inputmode": "tel", "autocomplete": "tel", "placeholder": "+92 300 1234567",
            }),
            "whatsapp_message": forms.Textarea(attrs={"rows": 2, "maxlength": 300}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.whatsapp_number and not self.is_bound:
            self.initial["whatsapp_number"] = self.instance.whatsapp_display

    def clean_whatsapp_number(self):
        return normalize_whatsapp_number(self.cleaned_data.get("whatsapp_number", ""))

    def clean_whatsapp_message(self):
        return " ".join(self.cleaned_data.get("whatsapp_message", "").split())


class AboutForm(CmsModelForm):
    media_fields = {"about_image": ("image", MediaAsset.Folder.PROFILE)}
    alt_text_field = "full_name"

    class Meta:
        model = Profile
        fields = ["about", "about_image"]
        widgets = {"about": forms.Textarea(attrs={"rows": 14})}


# --------------------------------------------------------------------------
# Content forms
# --------------------------------------------------------------------------
class ExperienceForm(TechnologiesMixin, CmsModelForm):
    fieldsets = [
        ("Role", "", ["role", "company", "company_url", "employment_type", "location"]),
        ("Dates", "Leave dates empty if you prefer not to show them.", ["start_date", "end_date", "is_current"]),
        ("Details", "", ["description", "technologies_text"]),
        ("Display", "", ["is_published", "order"]),
    ]

    class Meta:
        model = Experience
        fields = ["role", "company", "company_url", "employment_type", "location", "start_date", "end_date",
                  "is_current", "description", "is_published", "order"]
        widgets = {"start_date": DATE_WIDGET, "end_date": DATE_WIDGET, "description": forms.Textarea(attrs={"rows": 8})}


class EducationForm(CmsModelForm):
    fieldsets = [
        ("Programme", "", ["degree", "field_of_study", "institution", "institution_url", "location"]),
        ("Dates", "", ["start_date", "end_date", "is_current"]),
        ("Details", "", ["grade", "description"]),
        ("Display", "", ["is_visible", "order"]),
    ]

    class Meta:
        model = Education
        fields = ["degree", "field_of_study", "institution", "institution_url", "location", "start_date",
                  "end_date", "is_current", "grade", "description", "is_visible", "order"]
        widgets = {"start_date": DATE_WIDGET, "end_date": DATE_WIDGET, "description": forms.Textarea(attrs={"rows": 5})}


class CertificationForm(CmsModelForm):
    media_fields = {"image": ("image", MediaAsset.Folder.SITE)}
    alt_text_field = "title"
    fieldsets = [
        ("Details", "", ["title", "kind", "issuer", "issue_date", "description"]),
        ("Credential", "", ["credential_id", "credential_url", "image"]),
        ("Display", "", ["is_visible", "order"]),
    ]

    class Meta:
        model = Certification
        fields = ["title", "kind", "issuer", "issue_date", "description", "credential_id", "credential_url",
                  "image", "is_visible", "order"]
        widgets = {"issue_date": DATE_WIDGET, "description": forms.Textarea(attrs={"rows": 4})}


class SkillCategoryForm(CmsModelForm):
    class Meta:
        model = SkillCategory
        fields = ["name", "description", "is_visible", "order"]


class SkillForm(CmsModelForm):
    class Meta:
        model = Skill
        fields = ["name", "category", "proficiency", "is_visible", "order"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].empty_label = None


class SocialLinkForm(CmsModelForm):
    class Meta:
        model = SocialLink
        fields = ["platform", "url", "label", "icon", "show_in_hero", "show_in_contact", "is_visible", "order"]

    def clean_url(self):
        url = self.cleaned_data["url"].strip()
        if "@" in url and ":" not in url:  # bare email address
            url = f"mailto:{url}"
        return url

    def clean_icon(self):
        icon = self.cleaned_data["icon"].strip().lower()
        if icon and not all(c.isalnum() or c == "-" for c in icon):
            raise forms.ValidationError("Use a Feather icon name such as “globe” or “book-open”.")
        return icon


# --------------------------------------------------------------------------
# Projects
# --------------------------------------------------------------------------
class ProjectForm(TechnologiesMixin, CmsModelForm):
    media_fields = {
        "cover": ("image", MediaAsset.Folder.PROJECTS),
        "video": ("video", MediaAsset.Folder.VIDEOS),
        "video_poster": ("image", MediaAsset.Folder.PROJECTS),
    }
    alt_text_field = "title"
    new_screenshots = MultipleFileField(
        label="Add screenshots",
        help_text="Select one or more JPG, PNG or WEBP images. You can add captions and reorder them after saving.",
        validators=[validate_image_upload],
        widget=MultipleFileInput(attrs={"accept": IMAGE_ACCEPT, "data-multi-preview": "1"}),
    )
    fieldsets = [
        ("Basics", "", ["title", "slug", "summary", "category", "project_date", "technologies_text"]),
        ("Project description",
         "Three optional sections shown on the project page, each with its own link in the page's section menu. "
         "Empty sections are hidden automatically. Use the toolbar for headings, bold, italic, lists, links and images.",
         ["overview", "problem_statement", "proposed_solution"]),
        ("Images", "", ["cover", "new_screenshots"]),
        ("Video", "Show an uploaded MP4 or a YouTube/Vimeo video on the project page.",
         ["video_type", "video", "video_poster", "video_url"]),
        ("Links", "", ["github_url", "live_url", "case_study_url", "case_study_label"]),
        ("Display", "", ["is_featured", "order"]),
    ]

    class Meta:
        model = Project
        fields = ["title", "slug", "summary", "category", "project_date",
                  "overview", "problem_statement", "proposed_solution", "cover",
                  "video_type", "video", "video_poster", "video_url", "github_url", "live_url",
                  "case_study_url", "case_study_label", "is_featured", "order"]
        widgets = {
            "project_date": DATE_WIDGET,
            "summary": forms.Textarea(attrs={"rows": 2, "maxlength": 300}),
            "overview": RichTextArea(),
            "problem_statement": RichTextArea(),
            "proposed_solution": RichTextArea(),
            "video_type": forms.RadioSelect,
            "category": forms.TextInput(attrs={"list": "category-suggestions", "autocomplete": "off"}),
        }

    def _post_clean(self):
        # Let the model accept "local video" when the file is being uploaded in this request.
        self.instance._pending_video_upload = bool(self.cleaned_data.get("video_upload"))
        super()._post_clean()

    def clean_slug(self):
        from django.utils.text import slugify

        return slugify(self.cleaned_data.get("slug") or "")

    def save_with_status(self, action: str) -> Project:
        project = self.save(commit=False)
        if action == "publish":
            project.status = Project.Status.PUBLISHED
        elif action == "draft":
            project.status = Project.Status.DRAFT
        project.save()
        self.save_m2m()
        self.save_technologies(project)
        from apps.portfolio.services import add_project_screenshots

        uploads = self.cleaned_data.get("new_screenshots") or []
        if uploads:
            add_project_screenshots(project, uploads)
        return project


class ProjectImageForm(forms.ModelForm):
    replace_file = forms.FileField(
        required=False, label="Replace image", validators=[validate_image_upload],
        widget=forms.FileInput(attrs={"accept": IMAGE_ACCEPT}),
    )

    class Meta:
        model = ProjectImage
        fields = ["caption", "alt_text", "order"]
        widgets = {"order": forms.NumberInput(attrs={"min": 0, "class": "input-narrow"})}

    def save(self, commit=True):
        image = super().save(commit=False)
        upload = self.cleaned_data.get("replace_file")
        if upload:
            # New asset (the old one may be used elsewhere); the old file stays in the library.
            image.asset = create_media_asset(upload, "image", MediaAsset.Folder.PROJECTS,
                                             alt_text=image.alt_text)
        if commit:
            image.save()
        return image


ProjectImageFormSet = inlineformset_factory(
    Project, ProjectImage, form=ProjectImageForm, extra=0, can_delete=True,
)


class ScreenshotAddForm(forms.Form):
    files = MultipleFileField(
        label="Upload screenshots", validators=[validate_image_upload],
        widget=MultipleFileInput(attrs={"accept": IMAGE_ACCEPT, "data-multi-preview": "1"}),
    )
    library_assets = forms.ModelMultipleChoiceField(
        queryset=MediaAsset.objects.filter(kind=MediaAsset.Kind.IMAGE), required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("files") and not cleaned.get("library_assets"):
            raise forms.ValidationError("Choose at least one image to upload or pick one from the library.")
        return cleaned


# --------------------------------------------------------------------------
# Sections
# --------------------------------------------------------------------------
class SectionForm(forms.ModelForm):
    class Meta:
        model = Section
        fields = ["nav_label", "heading", "intro", "is_enabled", "show_in_nav", "order"]
        widgets = {
            "intro": forms.Textarea(attrs={"rows": 2}),
            "order": forms.NumberInput(attrs={"min": 0, "class": "input-narrow"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.is_hero:
            for name in ("is_enabled", "show_in_nav", "order"):
                self.fields[name].disabled = True
            self.fields["heading"].help_text = "Not shown publicly; the hero uses your profile details."

    def clean(self):
        cleaned = super().clean()
        if self.instance.is_hero:
            cleaned["is_enabled"], cleaned["order"], cleaned["show_in_nav"] = True, 0, False
        return cleaned


SectionFormSet = modelformset_factory(Section, form=SectionForm, extra=0, can_delete=False)


# --------------------------------------------------------------------------
# Appearance
# --------------------------------------------------------------------------
class ColorInput(forms.TextInput):
    input_type = "color"


class AppearanceForm(CmsFormMixin, forms.ModelForm):
    fieldsets = [
        ("Colour mode", "", ["default_mode", "allow_visitor_toggle"]),
        ("Dark theme", "", [f"dark_{k}" for k in themes.COLOR_KEYS]),
        ("Light theme", "", [f"light_{k}" for k in themes.COLOR_KEYS]),
        ("Typography & layout", "", ["font_family", "content_width", "nav_style", "border_radius"]),
        ("Motion", "", ["enable_animations", "enable_hover_effects"]),
    ]

    class Meta:
        model = AppearanceSettings
        exclude = ["id"]
        widgets = {
            **{f"{m}_{k}": ColorInput(attrs={"data-color": f"{m}_{k}"}) for m in ("dark", "light") for k in themes.COLOR_KEYS},
            "content_width": forms.NumberInput(attrs={"min": 640, "max": 1400, "step": 10, "data-live": "content_width"}),
            "border_radius": forms.NumberInput(attrs={"min": 0, "max": 24, "data-live": "border_radius"}),
            "font_family": forms.Select(attrs={"data-live": "font_family"}),
            "nav_style": forms.Select(attrs={"data-live": "nav_style"}),
            "default_mode": forms.Select(attrs={"data-live": "default_mode"}),
        }

    def clean(self):
        cleaned = super().clean()
        for name, value in list(cleaned.items()):
            if name.startswith(("dark_", "light_")) and isinstance(value, str):
                cleaned[name] = value.lower()
        return cleaned

    def contrast_warnings(self) -> list[str]:
        warnings = []
        for mode in ("dark", "light"):
            bg = self.cleaned_data.get(f"{mode}_bg")
            surface = self.cleaned_data.get(f"{mode}_surface")
            pairs = [
                ("primary text", self.cleaned_data.get(f"{mode}_text"), 4.5),
                ("secondary text", self.cleaned_data.get(f"{mode}_text_secondary"), 4.5),
                ("accent", self.cleaned_data.get(f"{mode}_accent"), 3.0),
            ]
            for label, color, minimum in pairs:
                for bg_label, background in (("background", bg), ("cards", surface)):
                    if color and background and themes.contrast_ratio(color, background) < minimum:
                        ratio = themes.contrast_ratio(color, background)
                        warnings.append(
                            f"{mode.title()} theme: {label} on {bg_label} has low contrast "
                            f"({ratio:.1f}:1, recommended {minimum}:1)."
                        )
                        break
        return warnings


# --------------------------------------------------------------------------
# SEO, general settings, resume
# --------------------------------------------------------------------------
class SeoForm(CmsModelForm):
    media_fields = {"favicon": ("image", MediaAsset.Folder.SITE), "og_image": ("image", MediaAsset.Folder.SITE)}
    fieldsets = [
        ("Search results", "", ["site_title", "meta_description", "meta_keywords", "canonical_url"]),
        ("Sharing", "Used when your site is shared on LinkedIn, X, WhatsApp, etc.", ["og_image", "twitter_handle"]),
        ("Browser", "", ["favicon"]),
    ]

    class Meta:
        model = SiteSettings
        fields = ["site_title", "meta_description", "meta_keywords", "canonical_url", "og_image",
                  "twitter_handle", "favicon"]
        widgets = {"meta_description": forms.Textarea(attrs={"rows": 3, "maxlength": 300})}

    def clean_twitter_handle(self):
        handle = self.cleaned_data["twitter_handle"].strip()
        return f"@{handle.lstrip('@')}" if handle else ""


class GeneralSettingsForm(CmsModelForm):
    fieldsets = [
        ("Contact form & email notifications",
         "Messages are always saved in Messages first. If a notification email is set and SMTP is configured, "
         "a copy is emailed to you with the visitor as reply-to.",
         ["contact_form_enabled", "contact_notify_email", "contact_success_message"]),
        ("Content display", "", ["projects_visible_initially", "show_skill_proficiency", "show_sample_badges"]),
        ("Footer", "", ["footer_text"]),
    ]

    class Meta:
        model = SiteSettings
        fields = ["contact_form_enabled", "contact_notify_email", "contact_success_message", "projects_visible_initially",
                  "show_skill_proficiency", "show_sample_badges", "footer_text"]


class ResumeForm(forms.Form):
    file = forms.FileField(
        label="Resume PDF", validators=[validate_pdf_upload],
        widget=forms.FileInput(attrs={"accept": PDF_ACCEPT}),
    )


class ResumeVisibilityForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = ["show_resume"]


# --------------------------------------------------------------------------
# Media library
# --------------------------------------------------------------------------
class MediaUploadForm(forms.Form):
    files = MultipleFileField(
        label="Files", max_files=30,
        help_text="Images (JPG, PNG, WEBP) or MP4 videos. Several files at once are fine.",
        widget=MultipleFileInput(attrs={"accept": f"{IMAGE_ACCEPT},{VIDEO_ACCEPT}", "data-multi-preview": "1"}),
    )

    def clean_files(self):
        from pathlib import Path

        files = self.cleaned_data["files"]
        if not files:
            raise forms.ValidationError("Choose at least one file.")
        errors, classified = [], []
        for f in files:
            is_image = Path(f.name).suffix.lower() in IMAGE_EXTENSIONS
            try:
                (validate_image_upload if is_image else validate_video_upload)(f)
            except forms.ValidationError as exc:
                errors.append(f"{f.name}: {' '.join(exc.messages)}")
            else:
                classified.append((f, MediaAsset.Kind.IMAGE if is_image else MediaAsset.Kind.VIDEO))
        if errors:
            raise forms.ValidationError(errors)
        return classified


class MediaEditForm(forms.ModelForm):
    class Meta:
        model = MediaAsset
        fields = ["title", "alt_text"]


class MediaReplaceForm(forms.Form):
    file = forms.FileField(label="New file")

    def __init__(self, *args, asset: MediaAsset, **kwargs):
        super().__init__(*args, **kwargs)
        self.asset = asset
        is_image = asset.is_image
        self.fields["file"].widget = forms.FileInput(attrs={"accept": IMAGE_ACCEPT if is_image else VIDEO_ACCEPT})
        self.fields["file"].validators = [validate_image_upload if is_image else validate_video_upload]
        self.fields["file"].help_text = (
            "Must be an image (JPG, PNG, WEBP)." if is_image else "Must be an MP4 video."
        ) + " Every page using this file will show the new version."
