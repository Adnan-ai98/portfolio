"""Custom CMS views at /admin-panel/. Every view requires an active staff user."""

from django.conf import settings as django_settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Prefetch, ProtectedError, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from apps.contact import services as contact_services
from apps.contact.models import ContactMessage
from apps.core import themes
from apps.core.media import create_media_asset, delete_unused_assets, replace_media_file
from apps.core.models import AppearanceSettings, MediaAsset, Profile, Section, SiteSettings
from apps.core.site import get_sections
from apps.portfolio import sample_content
from apps.portfolio.models import Project, Skill, SkillCategory, Technology
from apps.portfolio.services import add_project_screenshots, delete_project, move_item

from . import services
from .crud import safe_next
from .decorators import staff_required
from .forms import (
    AboutForm,
    AppearanceForm,
    DashboardPasswordChangeForm,
    GeneralSettingsForm,
    MediaEditForm,
    MediaReplaceForm,
    MediaUploadForm,
    ProfileForm,
    ProjectImageFormSet,
    ResumeForm,
    ResumeVisibilityForm,
    ScreenshotAddForm,
    SectionFormSet,
    SeoForm,
    StaffAuthenticationForm,
)


# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
class DashboardLoginView(auth_views.LoginView):
    template_name = "registration/login.html"
    authentication_form = StaffAuthenticationForm
    redirect_authenticated_user = True


class DashboardLogoutView(auth_views.LogoutView):
    """POST-only logout (Django 5 default) so it cannot be triggered by a link/image."""


@method_decorator(staff_required, name="dispatch")
class DashboardPasswordChangeView(auth_views.PasswordChangeView):
    template_name = "dashboard/account/password.html"
    form_class = DashboardPasswordChangeForm
    success_url = reverse_lazy("dashboard:overview")

    def form_valid(self, form):
        messages.success(self.request, "Your password has been changed.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), "page_title": "Change password"}


# --------------------------------------------------------------------------
# Overview
# --------------------------------------------------------------------------
@never_cache
@staff_required
def overview(request):
    context = {
        "page_title": "Overview",
        "stats": services.overview_stats(),
        "checklist": services.setup_checklist(request),
        "recent_messages": ContactMessage.objects.all()[:5],
        "recent_projects": Project.objects.select_related("cover").order_by("-updated_at")[:4],
        "sample_counts": sample_content.sample_counts(),
    }
    context["sample_total"] = sum(context["sample_counts"].values())
    return render(request, "dashboard/overview.html", context)


# --------------------------------------------------------------------------
# Single-object settings pages (profile, about, SEO, general)
# --------------------------------------------------------------------------
def _singleton_form_view(request, *, form_class, instance, title, description, template="dashboard/simple_form.html",
                         success="Changes saved.", extra=None):
    if request.method == "POST":
        form = form_class(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, success)
            return redirect(request.path)
        messages.error(request, "Please correct the errors below.")
        status = 400
    else:
        form = form_class(instance=instance)
        status = 200
    context = {"form": form, "page_title": title, "page_description": description, **(extra or {})}
    return render(request, template, context, status=status)


@staff_required
def profile_edit(request):
    return _singleton_form_view(
        request, form_class=ProfileForm, instance=Profile.load(), title="Profile",
        description="Your name, headline, hero content, availability and contact details.",
        success="Profile saved.",
    )


@staff_required
def about_edit(request):
    return _singleton_form_view(
        request, form_class=AboutForm, instance=Profile.load(), title="About",
        description="The “About me” section. Use simple Markdown for paragraphs, bold text, links and lists.",
        success="About section saved.",
    )


@staff_required
def seo_edit(request):
    return _singleton_form_view(
        request, form_class=SeoForm, instance=SiteSettings.load(), title="SEO & sharing",
        description="How your site appears in search results and when shared. Project pages use their own title, summary and cover automatically.",
        success="SEO settings saved.",
    )


@staff_required
def settings_edit(request):
    return _singleton_form_view(
        request, form_class=GeneralSettingsForm, instance=SiteSettings.load(), title="General settings",
        description="Site-wide behaviour, sample content and account tools.",
        template="dashboard/settings/general.html", success="Settings saved.",
        extra={
            "sample_counts": sample_content.sample_counts(),
            "email_config": contact_services.email_configuration(),
            "notify_recipient": contact_services.notification_recipient(SiteSettings.load()),
            "env_recipient": django_settings.CONTACT_NOTIFY_EMAIL,
        },
    )


@staff_required
@require_POST
def send_test_email(request):
    recipient = contact_services.notification_recipient(SiteSettings.load())
    target = reverse("dashboard:settings") + "#email-status"
    if not recipient:
        messages.error(request, "Set a notification email address first, then save.")
        return redirect(target)
    try:
        contact_services.send_test_email(recipient)
    except Exception as exc:  # show why (never includes the password)
        messages.error(request, f"Test email to {recipient} failed — {type(exc).__name__}: {str(exc)[:200]}")
    else:
        config = contact_services.email_configuration()
        if config["mode"] == "console":
            messages.warning(request, "SMTP is not configured, so the test email was printed in the server terminal "
                                      "instead of being sent. See README → Email notifications.")
        else:
            messages.success(request, f"Test email sent to {recipient}. Check the inbox (and spam folder).")
    return redirect(target)


@staff_required
@require_POST
def sample_content_action(request, action):
    if action == "load":
        created = sample_content.load_sample_content()
        total = sum(created.values())
        messages.success(request, f"Loaded {total} starter item(s)." if total else "Starter content is already loaded.")
    elif action == "remove":
        removed = sample_content.remove_sample_content()
        messages.success(request, f"Removed {removed} sample item(s). Your own content was not touched.")
    return redirect(safe_next(request, reverse("dashboard:settings")))


# --------------------------------------------------------------------------
# Skills (categories + skills on one page)
# --------------------------------------------------------------------------
@staff_required
def skills_overview(request):
    categories = SkillCategory.objects.prefetch_related(
        Prefetch("skills", queryset=Skill.objects.order_by("order", "pk"))
    )
    return render(request, "dashboard/skills/list.html", {
        "page_title": "Skills",
        "categories": categories,
        "show_proficiency": SiteSettings.load().show_skill_proficiency,
    })


# --------------------------------------------------------------------------
# Projects
# --------------------------------------------------------------------------
def _project_form_context(request, form, project, formset=None, add_form=None):
    return {
        "form": form,
        "object": project,
        "page_title": "Edit project" if project else "Add project",
        "screenshot_formset": formset if formset is not None else (ProjectImageFormSet(instance=project, prefix="shots") if project else None),
        "screenshot_add_form": add_form or ScreenshotAddForm(prefix="add"),
        "library_images": MediaAsset.objects.filter(kind=MediaAsset.Kind.IMAGE).order_by("-uploaded_at")[:60],
        "technology_names": Technology.objects.values_list("name", flat=True),
        "category_names": Project.objects.exclude(category="").values_list("category", flat=True).distinct(),
    }


@staff_required
def project_form(request, pk=None):
    from .forms import ProjectForm

    project = get_object_or_404(Project, pk=pk) if pk else None
    if request.method == "POST":
        form = ProjectForm(request.POST, request.FILES, instance=project)
        action = request.POST.get("_action", "save")
        if form.is_valid():
            with transaction.atomic():
                saved = form.save_with_status(action)
            if action == "preview":
                messages.success(request, f"“{saved}” saved. This is the preview.")
                return redirect("dashboard:project_preview", saved.pk)
            state = "published" if saved.is_published else "saved as a draft"
            messages.success(request, f"Project “{saved}” {state}.")
            if action == "close":
                return redirect("dashboard:project_list")
            return redirect("dashboard:project_edit", saved.pk)
        messages.error(request, "Please correct the errors below.")
        return render(request, "dashboard/projects/form.html", _project_form_context(request, form, project), status=400)
    form = ProjectForm(instance=project, initial={} if project else {"order": Project.objects.count()})
    return render(request, "dashboard/projects/form.html", _project_form_context(request, form, project))


@staff_required
@require_POST
def project_screenshots_update(request, pk):
    project = get_object_or_404(Project, pk=pk)
    formset = ProjectImageFormSet(request.POST, request.FILES, instance=project, prefix="shots")
    if not formset.is_valid():
        messages.error(request, "Some screenshots could not be saved. Please check the highlighted fields.")
        from .forms import ProjectForm

        context = _project_form_context(request, ProjectForm(instance=project), project, formset=formset)
        return render(request, "dashboard/projects/form.html", context, status=400)

    removed_assets = [f.instance.asset for f in formset.deleted_forms if f.instance.pk]
    with transaction.atomic():
        formset.save()
        move = request.POST.get("move", "")
        if ":" in move:
            image_id, direction = move.split(":", 1)
            image = project.images.filter(pk=image_id).first()
            if image and direction in {"up", "down"}:
                move_item(image, direction, project.images.all())
        deleted_files = delete_unused_assets(removed_assets) if request.POST.get("delete_removed_files") else 0
    if formset.deleted_forms:
        note = f" {deleted_files} unused file(s) deleted from the media library." if deleted_files else ""
        messages.success(request, f"Removed {len(formset.deleted_forms)} screenshot(s).{note}")
    else:
        messages.success(request, "Screenshots updated.")
    return redirect(reverse("dashboard:project_edit", args=[project.pk]) + "#screenshots")


@staff_required
@require_POST
def project_screenshots_add(request, pk):
    project = get_object_or_404(Project, pk=pk)
    form = ScreenshotAddForm(request.POST, request.FILES, prefix="add")
    if form.is_valid():
        count = add_project_screenshots(project, form.cleaned_data["files"], form.cleaned_data["library_assets"])
        messages.success(request, f"Added {count} screenshot(s).")
        return redirect(reverse("dashboard:project_edit", args=[project.pk]) + "#screenshots")
    from .forms import ProjectForm

    messages.error(request, "No screenshots were added. " + " ".join(
        e for errors in form.errors.values() for e in errors))
    context = _project_form_context(request, ProjectForm(instance=project), project, add_form=form)
    return render(request, "dashboard/projects/form.html", context, status=400)


@staff_required
@require_POST
def project_set_status(request, pk):
    project = get_object_or_404(Project, pk=pk)
    target = request.POST.get("status")
    if target in Project.Status.values:
        project.status = target
        project.save()
        verb = "published" if project.is_published else "unpublished (now a draft)"
        messages.success(request, f"“{project}” {verb}.")
    return redirect(safe_next(request, reverse("dashboard:project_list")))


@staff_required
def project_delete(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if request.method == "POST":
        title = str(project)
        removed = delete_project(project, delete_media=bool(request.POST.get("delete_media")))
        extra = f" {removed} unused media file(s) were also deleted." if removed else ""
        messages.success(request, f"Project “{title}” deleted.{extra}")
        return redirect("dashboard:project_list")
    return render(request, "dashboard/projects/confirm_delete.html", {
        "object": project, "page_title": "Delete project", "media_count": len(project.media_assets()),
    })


@never_cache
@staff_required
def project_preview(request, pk):
    """Staff-only preview of any project (including drafts) using the public template."""
    from apps.portfolio.selectors import project_for_detail
    from apps.portfolio.views import render_project_detail

    project = project_for_detail(Project.objects.all(), pk=pk)
    response = render_project_detail(request, project, preview=True)
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


# --------------------------------------------------------------------------
# Sections
# --------------------------------------------------------------------------
@staff_required
def sections_edit(request):
    get_sections()  # make sure all default sections exist
    queryset = Section.objects.all()
    if request.method == "POST":
        formset = SectionFormSet(request.POST, queryset=queryset)
        if formset.is_valid():
            with transaction.atomic():
                formset.save()
                move = request.POST.get("move", "")
                if ":" in move:
                    section_id, direction = move.split(":", 1)
                    section = Section.objects.filter(pk=section_id).exclude(key=Section.Key.HERO).first()
                    if section and direction in {"up", "down"}:
                        move_item(section, direction, Section.objects.exclude(key=Section.Key.HERO))
                        # keep hero first
                        Section.objects.filter(key=Section.Key.HERO).update(order=0)
                        for index, s in enumerate(Section.objects.exclude(key=Section.Key.HERO).order_by("order", "pk"), start=1):
                            if s.order != index:
                                Section.objects.filter(pk=s.pk).update(order=index)
            messages.success(request, "Sections updated.")
            return redirect("dashboard:sections")
        messages.error(request, "Please correct the errors below.")
        status = 400
    else:
        formset = SectionFormSet(queryset=queryset)
        status = 200
    return render(request, "dashboard/sections/list.html", {"formset": formset, "page_title": "Sections"}, status=status)


# --------------------------------------------------------------------------
# Appearance
# --------------------------------------------------------------------------
@staff_required
def appearance_edit(request):
    appearance = AppearanceSettings.load()
    if request.method == "POST":
        form = AppearanceForm(request.POST, instance=appearance)
        if form.is_valid():
            form.save()
            messages.success(request, "Appearance saved. The public site now uses these settings.")
            for warning in form.contrast_warnings():
                messages.warning(request, warning)
            return redirect("dashboard:appearance")
        messages.error(request, "Please correct the errors below.")
        status = 400
    else:
        form = AppearanceForm(instance=appearance)
        status = 200
    context = {
        "form": form,
        "page_title": "Appearance",
        "accent_presets": themes.ACCENT_PRESETS,
        "background_presets": themes.BACKGROUND_PRESETS,
        "defaults": themes.DEFAULT_COLORS,
    }
    return render(request, "dashboard/appearance/form.html", context, status=status)


@staff_required
@require_POST
def appearance_reset(request):
    appearance = AppearanceSettings.load()
    appearance.reset_to_defaults()
    appearance.save()
    messages.success(request, "Appearance reset to the default navy & mint theme.")
    return redirect("dashboard:appearance")


@never_cache
@xframe_options_sameorigin
@staff_required
def appearance_preview(request):
    """The public homepage, framed by the Appearance page for live preview."""
    from apps.portfolio.views import render_home

    return render_home(request, preview=False)


# --------------------------------------------------------------------------
# Media library
# --------------------------------------------------------------------------
@staff_required
def media_list(request):
    qs = MediaAsset.objects.all()
    query = request.GET.get("q", "").strip()
    kind = request.GET.get("kind", "")
    usage = request.GET.get("usage", "")
    if query:
        qs = qs.filter(Q(original_name__icontains=query) | Q(title__icontains=query) | Q(alt_text__icontains=query))
    if kind in MediaAsset.Kind.values:
        qs = qs.filter(kind=kind)
    page = Paginator(qs, 24).get_page(request.GET.get("page"))
    items = list(page.object_list)
    usage_map = {a.pk: a.is_in_use for a in items}
    if usage in {"used", "unused"}:
        # Filter after computing usage (small libraries; keeps logic in one place).
        want = usage == "used"
        filtered = [a for a in MediaAsset.objects.filter(pk__in=qs.values("pk")) if a.is_in_use == want]
        page = Paginator(filtered, 24).get_page(request.GET.get("page"))
        items = list(page.object_list)
        usage_map = {a.pk: want for a in items}

    if request.method == "POST":
        upload_form = MediaUploadForm(request.POST, request.FILES)
        if upload_form.is_valid():
            created = [create_media_asset(f, kind_) for f, kind_ in upload_form.cleaned_data["files"]]
            messages.success(request, f"Uploaded {len(created)} file(s).")
            return redirect("dashboard:media_list")
        messages.error(request, "Upload failed. See the details below.")
        status = 400
    else:
        upload_form = MediaUploadForm()
        status = 200
    return render(request, "dashboard/media/list.html", {
        "page_title": "Media library",
        "page": page,
        "items": [(a, usage_map.get(a.pk, False)) for a in items],
        "upload_form": upload_form,
        "query": query, "kind": kind, "usage": usage,
        "is_filtered": bool(query or kind or usage),
        "total_count": MediaAsset.objects.count(),
    }, status=status)


@staff_required
def media_detail(request, pk):
    asset = get_object_or_404(MediaAsset, pk=pk)
    edit_form = MediaEditForm(instance=asset)
    replace_form = MediaReplaceForm(asset=asset)
    status = 200
    if request.method == "POST":
        if "replace" in request.POST:
            replace_form = MediaReplaceForm(request.POST, request.FILES, asset=asset)
            if replace_form.is_valid():
                replace_media_file(asset, replace_form.cleaned_data["file"])
                messages.success(request, "File replaced. Everywhere it is used now shows the new version.")
                return redirect("dashboard:media_detail", asset.pk)
        else:
            edit_form = MediaEditForm(request.POST, instance=asset)
            if edit_form.is_valid():
                edit_form.save()
                messages.success(request, "Details saved.")
                return redirect("dashboard:media_detail", asset.pk)
        messages.error(request, "Please correct the errors below.")
        status = 400
    return render(request, "dashboard/media/detail.html", {
        "page_title": asset.display_name,
        "asset": asset,
        "usages": asset.get_usages(),
        "edit_form": edit_form,
        "replace_form": replace_form,
    }, status=status)


@staff_required
def media_delete(request, pk):
    asset = get_object_or_404(MediaAsset, pk=pk)
    usages = asset.get_usages()
    if request.method == "POST":
        if usages:
            messages.error(request, "This file is still in use. Remove it from the items listed below first.")
            return redirect("dashboard:media_detail", asset.pk)
        name = asset.display_name
        try:
            asset.delete()
        except ProtectedError:
            messages.error(request, "This file is still in use and cannot be deleted.")
            return redirect("dashboard:media_detail", asset.pk)
        messages.success(request, f"“{name}” deleted.")
        return redirect("dashboard:media_list")
    return render(request, "dashboard/media/confirm_delete.html", {
        "page_title": "Delete media", "asset": asset, "usages": usages,
    })


# --------------------------------------------------------------------------
# Resume
# --------------------------------------------------------------------------
@staff_required
def resume_manage(request):
    site = SiteSettings.load()
    form = ResumeForm()
    visibility_form = ResumeVisibilityForm(instance=site)
    status = 200
    if request.method == "POST":
        if "upload" in request.POST:
            form = ResumeForm(request.POST, request.FILES)
            if form.is_valid():
                upload = form.cleaned_data["file"]
                old_name = site.resume.name if site.resume else ""
                site.resume.save(upload.name, upload, save=False)
                site.resume_original_name = upload.name[:255]
                site.resume_uploaded_at = timezone.now()
                site.resume_size = upload.size
                site.save()
                if old_name and old_name != site.resume.name:
                    site.resume.storage.delete(old_name)
                messages.success(request, "Resume uploaded. The download button is now live.")
                return redirect("dashboard:resume")
        elif "visibility" in request.POST:
            visibility_form = ResumeVisibilityForm(request.POST, instance=site)
            if visibility_form.is_valid():
                visibility_form.save()
                messages.success(request, "Resume visibility saved.")
                return redirect("dashboard:resume")
        messages.error(request, "Please correct the errors below.")
        status = 400
    return render(request, "dashboard/resume/manage.html", {
        "page_title": "Resume", "site_settings": site, "form": form, "visibility_form": visibility_form,
    }, status=status)


@staff_required
def resume_remove(request):
    site = SiteSettings.load()
    if request.method == "POST":
        if site.resume:
            site.resume.delete(save=False)
        site.resume = ""
        site.resume_original_name = ""
        site.resume_uploaded_at = None
        site.resume_size = 0
        site.save()
        messages.success(request, "Resume removed. The download button is hidden until you upload a new one.")
        return redirect("dashboard:resume")
    return render(request, "dashboard/resume/confirm_remove.html", {"page_title": "Remove resume", "site_settings": site})


# --------------------------------------------------------------------------
# Contact messages
# --------------------------------------------------------------------------
@never_cache
@staff_required
def message_list(request):
    qs = ContactMessage.objects.all()
    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "")
    if query:
        qs = qs.filter(Q(name__icontains=query) | Q(email__icontains=query)
                       | Q(subject__icontains=query) | Q(message__icontains=query))
    if status_filter == "unread":
        qs = qs.filter(is_read=False)
    elif status_filter == "read":
        qs = qs.filter(is_read=True)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/messages/list.html", {
        "page_title": "Messages", "page": page, "query": query, "status_filter": status_filter,
        "is_filtered": bool(query or status_filter), "total_count": ContactMessage.objects.count(),
    })


@never_cache
@staff_required
def message_detail(request, pk):
    message = get_object_or_404(ContactMessage, pk=pk)
    if not message.is_read:
        message.is_read = True
        message.save(update_fields=["is_read"])
    return render(request, "dashboard/messages/detail.html", {"page_title": message.subject, "message_obj": message})


@staff_required
@require_POST
def message_toggle_read(request, pk):
    message = get_object_or_404(ContactMessage, pk=pk)
    message.is_read = not message.is_read
    message.save(update_fields=["is_read"])
    messages.success(request, f"Marked as {'read' if message.is_read else 'unread'}.")
    fallback = reverse("dashboard:message_list") if not message.is_read else reverse("dashboard:message_detail", args=[pk])
    return redirect(safe_next(request, fallback))


@staff_required
@require_POST
def message_mark_all_read(request):
    count = ContactMessage.objects.filter(is_read=False).update(is_read=True)
    messages.success(request, f"Marked {count} message(s) as read.")
    return redirect("dashboard:message_list")


@staff_required
def message_delete(request, pk):
    message = get_object_or_404(ContactMessage, pk=pk)
    if request.method == "POST":
        message.delete()
        messages.success(request, "Message deleted.")
        return redirect("dashboard:message_list")
    return render(request, "dashboard/messages/confirm_delete.html", {"page_title": "Delete message", "message_obj": message})


# --------------------------------------------------------------------------
# Backup
# --------------------------------------------------------------------------
@never_cache
@staff_required
def backup(request):
    if request.method == "POST":
        data = services.sqlite_backup_bytes()
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M")
        response = HttpResponse(data, content_type="application/vnd.sqlite3")
        response["Content-Disposition"] = f'attachment; filename="portfolio-backup-{stamp}.sqlite3"'
        response["Cache-Control"] = "no-store"
        return response
    stats = services.overview_stats()
    return render(request, "dashboard/settings/backup.html", {"page_title": "Backup", "stats": stats})


# --------------------------------------------------------------------------
# Rich-text editor helpers (project description sections)
# --------------------------------------------------------------------------
MAX_PREVIEW_CHARS = 50_000


@never_cache
@staff_required
@require_POST
def markdown_preview(request):
    """Render editor text exactly as the public site will (same sanitiser)."""
    from django.http import HttpResponseBadRequest

    from apps.core.text import render_markdown

    text = request.POST.get("text", "")
    if len(text) > MAX_PREVIEW_CHARS:
        return HttpResponseBadRequest("Text is too long to preview.")
    html = render_markdown(text) or '<p class="muted">Nothing to preview yet.</p>'
    return HttpResponse(html, content_type="text/html; charset=utf-8")


@staff_required
@require_POST
def inline_image_upload(request):
    """Upload an image from the editor toolbar into the media library."""
    from django.core.exceptions import ValidationError
    from django.http import JsonResponse

    from apps.core.validators import validate_image_upload

    upload = request.FILES.get("file")
    if not upload:
        return JsonResponse({"error": "Choose an image to upload."}, status=400)
    try:
        validate_image_upload(upload)
    except ValidationError as exc:
        return JsonResponse({"error": " ".join(exc.messages)}, status=400)
    from pathlib import Path as _Path

    alt = _Path(upload.name).stem.replace("-", " ").replace("_", " ").strip()[:120]
    asset = create_media_asset(upload, MediaAsset.Kind.IMAGE, MediaAsset.Folder.PROJECTS, alt_text=alt)
    return JsonResponse({"url": asset.url, "alt": alt, "id": asset.pk}, status=201)
