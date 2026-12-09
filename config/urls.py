"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin-panel/", include("apps.dashboard.urls")),
    path("", include("apps.core.urls")),
    path("", include("apps.contact.urls")),
    path("", include("apps.portfolio.urls")),
]

# Django's built-in admin is off by default (the custom CMS is /admin-panel/).
if settings.DJANGO_ADMIN_ENABLED:
    urlpatterns.insert(0, path(settings.DJANGO_ADMIN_URL, admin.site.urls))

# Serve user uploads from Django only during local development.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
