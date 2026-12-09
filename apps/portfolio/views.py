from django.shortcuts import render

from apps.contact.forms import ContactForm
from apps.core.site import get_site_bundle
from apps.core.text import plain_text

from .models import Project
from .selectors import home_page_data, visible_social_links, project_for_detail, public_nav_sections, related_projects


def person_json_ld(request, social_links) -> dict:
    bundle = get_site_bundle(request)
    profile, site = bundle.profile, bundle.settings
    base = site.canonical_url.rstrip("/") + "/" if site.canonical_url else request.build_absolute_uri("/")
    data = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": profile.full_name,
        "jobTitle": profile.title,
        "url": base,
        "sameAs": [link.url for link in social_links if link.is_external],
    }
    if profile.location:
        data["address"] = {"@type": "PostalAddress", "addressLocality": profile.location}
    return data


def render_home(request, *, contact_form=None, status=200, preview=False):
    context = home_page_data()
    site = get_site_bundle(request).settings
    context.update(
        {
            "contact_form": contact_form or ContactForm(),
            "is_home": True,
            "is_preview": preview,
            "initial_other_projects": max(0, site.projects_visible_initially - len(context["featured_projects"])),
            "person_json_ld": person_json_ld(request, visible_social_links()),
        }
    )
    return render(request, "portfolio/home.html", context, status=status)


def home(request):
    """Public single-page portfolio. All content comes from the database."""
    return render_home(request)


def render_project_detail(request, project: Project, *, preview: bool = False):
    profile = get_site_bundle(request).profile
    context = {
        "project": project,
        "related": related_projects(project),
        "nav_sections": public_nav_sections(),
        "is_home": False,
        "is_preview": preview,
        "page_title": f"{project.title} — {profile.full_name}",
        "page_description": project.summary or plain_text(project.overview, 160),
        "page_image": project.cover,
    }
    return render(request, "portfolio/project_detail.html", context)


def project_detail(request, slug: str):
    """Published projects only; drafts return 404 (staff preview lives in the dashboard)."""
    project = project_for_detail(Project.objects.published(), slug=slug)
    return render_project_detail(request, project)
