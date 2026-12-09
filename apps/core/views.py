from django.db import connection
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .site import get_site_bundle


@require_GET
@never_cache
def healthz(request):
    """Lightweight liveness check for hosting platforms: confirms the DB responds."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # pragma: no cover - only hit when the DB is unavailable
        return JsonResponse({"status": "error"}, status=503)
    return JsonResponse({"status": "ok"})


def _base_url(request) -> str:
    site = get_site_bundle(request).settings
    if site.canonical_url:
        return site.canonical_url.rstrip("/")
    return request.build_absolute_uri("/").rstrip("/")


@require_GET
def robots_txt(request):
    lines = [
        "User-agent: *",
        "Disallow: /admin-panel/",
        "Disallow: /healthz/",
        "",
        f"Sitemap: {_base_url(request)}{reverse('core:sitemap')}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


@require_GET
def sitemap_xml(request):
    from apps.portfolio.selectors import published_projects

    base = _base_url(request)
    bundle = get_site_bundle(request)
    lastmod_home = max(bundle.profile.updated_at, bundle.settings.updated_at)
    urls = [{"loc": f"{base}/", "lastmod": lastmod_home, "priority": "1.0"}]
    for project in published_projects():
        urls.append(
            {"loc": f"{base}{project.get_absolute_url()}", "lastmod": project.updated_at, "priority": "0.8"}
        )
    return render(request, "sitemap.xml", {"urls": urls}, content_type="application/xml; charset=utf-8")


@require_GET
def resume_download(request):
    """Serve the configured resume PDF (works in production without a media server)."""
    bundle = get_site_bundle(request)
    site = bundle.settings
    if not site.resume_available:
        raise Http404("No resume is available.")
    filename = f"{slugify(bundle.profile.full_name) or 'resume'}-resume.pdf"
    response = FileResponse(
        site.resume.open("rb"),
        as_attachment=request.GET.get("view") != "1",
        filename=filename,
        content_type="application/pdf",
    )
    response["Cache-Control"] = "no-cache"
    return response


def csrf_failure(request, reason=""):
    """Friendly, fully-styled page when a form's CSRF check fails."""
    return render(request, "403_csrf.html", status=403)
