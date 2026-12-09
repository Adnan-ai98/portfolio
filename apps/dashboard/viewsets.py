"""CRUD registrations for each content type managed in the dashboard."""

from django.urls import reverse

from apps.core.templatetags.site_tags import date_range
from apps.portfolio.models import (
    Certification,
    Education,
    Experience,
    Project,
    Skill,
    SkillCategory,
    SocialLink,
)

from .crud import Column, CrudViewSet, Filter, Toggle
from .forms import (
    CertificationForm,
    EducationForm,
    ExperienceForm,
    SkillCategoryForm,
    SkillForm,
    SocialLinkForm,
)

VISIBILITY_CHOICES = [("visible", "Visible"), ("hidden", "Hidden")]


def visibility_filter(field: str) -> Filter:
    return Filter(
        "visibility", "Visibility", VISIBILITY_CHOICES,
        lambda qs, v: qs.filter(**{field: v == "visible"}),
    )


class ExperienceViewSet(CrudViewSet):
    model = Experience
    form_class = ExperienceForm
    name = url_prefix = "experience"
    singular, plural = "experience entry", "Experience"
    description = "Jobs and internships, shown as a timeline. Use the arrows to change their order."
    columns = [
        Column("Role", lambda o: f"{o.role} · {o.company}", "link"),
        Column("Type", "get_employment_type_display"),
        Column("Dates", lambda o: date_range(o.start_date, o.end_date, o.is_current) or o.status_label, "muted"),
    ]
    search_fields = ("role", "company", "description", "location")
    filters = [visibility_filter("is_published")]
    toggles = [Toggle("is_published", "Visible", "Hidden")]
    prefetch_related = ("technologies",)


class EducationViewSet(CrudViewSet):
    model = Education
    form_class = EducationForm
    name = url_prefix = "education"
    singular, plural = "education entry", "Education"
    description = "Degrees and programmes."
    columns = [
        Column("Programme", lambda o: f"{o.degree}{' in ' + o.field_of_study if o.field_of_study else ''}", "link"),
        Column("Institution", "institution"),
        Column("Dates", lambda o: date_range(o.start_date, o.end_date, o.is_current), "muted"),
    ]
    search_fields = ("degree", "field_of_study", "institution")
    filters = [visibility_filter("is_visible")]
    toggles = [Toggle("is_visible", "Visible", "Hidden")]


class CertificationViewSet(CrudViewSet):
    model = Certification
    form_class = CertificationForm
    name = "certification"
    url_prefix = "certifications"
    singular, plural = "certification or achievement", "Certifications & achievements"
    description = "Certifications, courses, awards and other achievements."
    columns = [
        Column("Title", "title", "link"),
        Column("Type", "get_kind_display"),
        Column("Issuer", "issuer"),
        Column("Date", lambda o: o.issue_date.strftime("%b %Y") if o.issue_date else "", "muted"),
    ]
    search_fields = ("title", "issuer", "description")
    filters = [
        Filter("kind", "Type", list(Certification.Kind.choices), lambda qs, v: qs.filter(kind=v)),
        visibility_filter("is_visible"),
    ]
    toggles = [Toggle("is_visible", "Visible", "Hidden")]
    select_related = ("image",)


class SocialLinkViewSet(CrudViewSet):
    model = SocialLink
    form_class = SocialLinkForm
    name = "sociallink"
    url_prefix = "social-links"
    singular, plural = "social link", "Social links"
    description = "Profiles shown in the hero, mobile menu, contact section and footer. Only visible links appear publicly."
    columns = [
        Column("Platform", "display_label", "link"),
        Column("URL", "url", "muted"),
    ]
    search_fields = ("label", "url", "platform")
    toggles = [
        Toggle("is_visible", "Visible", "Hidden"),
        Toggle("show_in_hero", "In hero", "Not in hero"),
        Toggle("show_in_contact", "In contact", "Not in contact"),
    ]


class SkillCategoryViewSet(CrudViewSet):
    model = SkillCategory
    form_class = SkillCategoryForm
    name = "skillcategory"
    url_prefix = "skills/categories"
    singular, plural = "skill category", "Skills"
    include_list_view = False
    list_url_name = "dashboard:skills"
    toggles = [Toggle("is_visible", "Visible", "Hidden")]
    delete_note = "All skills in this category will be deleted too."


class SkillViewSet(CrudViewSet):
    model = Skill
    form_class = SkillForm
    name = "skill"
    url_prefix = "skills/items"
    singular, plural = "skill", "Skills"
    include_list_view = False
    list_url_name = "dashboard:skills"
    toggles = [Toggle("is_visible", "Visible", "Hidden")]
    select_related = ("category",)

    def order_scope(self, obj):
        return Skill.objects.filter(category=obj.category)

    def initial_for_create(self, request):
        category = request.GET.get("category")
        return {"category": category} if category and category.isdigit() else {}


class ProjectViewSet(CrudViewSet):
    """Projects reuse the generic list/move/toggle; create/edit/delete are custom views."""

    model = Project
    name = "project"
    url_prefix = "projects"
    singular, plural = "project", "Projects"
    description = "Add, edit, publish and order projects. Drafts are only visible to you (use Preview)."
    form_template_dir = "projects"
    columns = [
        Column("", lambda o: o.cover, "thumb"),
        Column("Title", "title", "link"),
        Column("Status", lambda o: o.get_status_display(), "status"),
        Column("Category", "category", "muted"),
        Column("Updated", "updated_at", "date"),
    ]
    search_fields = ("title", "summary", "category", "overview", "problem_statement", "proposed_solution", "technologies__name")
    filters = [
        Filter("status", "Status", list(Project.Status.choices), lambda qs, v: qs.filter(status=v)),
        Filter("featured", "Featured", [("yes", "Featured"), ("no", "Not featured")],
               lambda qs, v: qs.filter(is_featured=(v == "yes"))),
    ]
    toggles = [Toggle("is_featured", "Featured", "Not featured")]
    select_related = ("cover",)

    def url(self, action: str, *args) -> str:
        return reverse(f"dashboard:project_{action}", args=args)

    def get_urls(self):
        # Only list / move / toggle from the generic engine.
        return [u for u in super().get_urls() if u.name in {"project_list", "project_move", "project_toggle"}]


VIEWSETS = [
    ExperienceViewSet(),
    EducationViewSet(),
    CertificationViewSet(),
    SocialLinkViewSet(),
    SkillCategoryViewSet(),
    SkillViewSet(),
    ProjectViewSet(),
]
