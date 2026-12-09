"""Read-only queries for the public site (keeps query logic out of views/templates)."""

from django.db.models import Count, Prefetch, Q

from apps.core.site import get_sections

from .models import (
    Certification,
    Education,
    Experience,
    Project,
    ProjectImage,
    Skill,
    SkillCategory,
    SocialLink,
)


def visible_social_links():
    return list(SocialLink.objects.filter(is_visible=True))


def visible_experiences():
    return list(Experience.objects.filter(is_published=True).prefetch_related("technologies"))


def visible_skill_categories():
    skills = Skill.objects.filter(is_visible=True).order_by("order", "pk")
    categories = (
        SkillCategory.objects.filter(is_visible=True)
        .prefetch_related(Prefetch("skills", queryset=skills, to_attr="visible_skills"))
    )
    return [c for c in categories if c.visible_skills]


def published_projects():
    return list(
        Project.objects.published()
        .select_related("cover")
        .prefetch_related("technologies")
    )


def visible_education():
    return list(Education.objects.filter(is_visible=True))


def visible_certifications():
    return list(Certification.objects.filter(is_visible=True).select_related("image"))


def project_for_detail(queryset, **lookup) -> Project:
    from django.shortcuts import get_object_or_404

    return get_object_or_404(
        queryset.select_related("cover", "video", "video_poster").prefetch_related(
            "technologies",
            Prefetch("images", queryset=ProjectImage.objects.select_related("asset")),
        ),
        **lookup,
    )


def related_projects(project: Project, limit: int = 3) -> list[Project]:
    """Published projects sharing the category or technologies, best matches first."""
    tech_ids = list(project.technologies.values_list("pk", flat=True))
    condition = Q(technologies__in=tech_ids)
    if project.category:
        condition |= Q(category__iexact=project.category)
    return list(
        Project.objects.published()
        .exclude(pk=project.pk)
        .filter(condition)
        .annotate(shared=Count("technologies", filter=Q(technologies__in=tech_ids), distinct=True))
        .order_by("-shared", "order")
        .select_related("cover")
        .prefetch_related("technologies")
        .distinct()[:limit]
    )


def home_page_data() -> dict:
    """Everything the single-page portfolio needs, plus which sections to render."""
    from apps.core.models import Profile

    sections = get_sections()
    profile = Profile.load()
    content = {
        "about": bool(profile.about.strip() or profile.about_image_id),
        "experience": visible_experiences(),
        "skills": visible_skill_categories(),
        "projects": published_projects(),
        "education": visible_education(),
        "certifications": visible_certifications(),
    }
    # Sections without anything to show are skipped (with their nav links)
    # instead of rendering an empty block to visitors.
    rendered = []
    for section in sections:
        if not section.is_enabled and not section.is_hero:
            continue
        if section.key in content and not content[section.key]:
            continue
        rendered.append(section)

    projects = content["projects"]
    return {
        "sections": rendered,
        "nav_sections": [s for s in rendered if not s.is_hero and s.show_in_nav],
        "experiences": content["experience"],
        "skill_categories": content["skills"],
        "featured_projects": [p for p in projects if p.is_featured],
        "other_projects": [p for p in projects if not p.is_featured],
        "education_list": content["education"],
        "certifications": content["certifications"],
    }


def public_nav_sections() -> list:
    """Navigation for pages other than home (links point back to /#section)."""
    return home_page_data()["nav_sections"]
