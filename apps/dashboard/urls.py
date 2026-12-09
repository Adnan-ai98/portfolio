from django.urls import path

from . import views
from .viewsets import VIEWSETS

app_name = "dashboard"

urlpatterns = [
    # Auth
    path("login/", views.DashboardLoginView.as_view(), name="login"),
    path("logout/", views.DashboardLogoutView.as_view(), name="logout"),
    path("account/password/", views.DashboardPasswordChangeView.as_view(), name="password_change"),

    path("", views.overview, name="overview"),

    # Profile & content pages
    path("profile/", views.profile_edit, name="profile"),
    path("about/", views.about_edit, name="about"),
    path("skills/", views.skills_overview, name="skills"),

    # Projects (custom form, screenshots, preview, status)
    path("projects/new/", views.project_form, name="project_create"),
    path("projects/<int:pk>/edit/", views.project_form, name="project_edit"),
    path("projects/<int:pk>/delete/", views.project_delete, name="project_delete"),
    path("projects/<int:pk>/preview/", views.project_preview, name="project_preview"),
    path("projects/<int:pk>/status/", views.project_set_status, name="project_status"),
    path("projects/<int:pk>/screenshots/", views.project_screenshots_update, name="project_screenshots"),
    path("projects/<int:pk>/screenshots/add/", views.project_screenshots_add, name="project_screenshots_add"),

    # Site
    path("sections/", views.sections_edit, name="sections"),
    path("appearance/", views.appearance_edit, name="appearance"),
    path("appearance/reset/", views.appearance_reset, name="appearance_reset"),
    path("appearance/preview/", views.appearance_preview, name="appearance_preview"),
    path("seo/", views.seo_edit, name="seo"),
    path("settings/", views.settings_edit, name="settings"),
    path("settings/sample-content/<str:action>/", views.sample_content_action, name="sample_content"),
    path("settings/test-email/", views.send_test_email, name="send_test_email"),
    path("backup/", views.backup, name="backup"),

    # Files
    path("editor/preview/", views.markdown_preview, name="markdown_preview"),
    path("editor/upload-image/", views.inline_image_upload, name="inline_image_upload"),
    path("media/", views.media_list, name="media_list"),
    path("media/<int:pk>/", views.media_detail, name="media_detail"),
    path("media/<int:pk>/delete/", views.media_delete, name="media_delete"),
    path("resume/", views.resume_manage, name="resume"),
    path("resume/remove/", views.resume_remove, name="resume_remove"),

    # Messages
    path("messages/", views.message_list, name="message_list"),
    path("messages/mark-all-read/", views.message_mark_all_read, name="message_mark_all_read"),
    path("messages/<int:pk>/", views.message_detail, name="message_detail"),
    path("messages/<int:pk>/toggle-read/", views.message_toggle_read, name="message_toggle_read"),
    path("messages/<int:pk>/delete/", views.message_delete, name="message_delete"),
]

for viewset in VIEWSETS:
    urlpatterns += viewset.get_urls()
