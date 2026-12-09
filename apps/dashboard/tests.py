import sqlite3
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import URLPattern, reverse

from apps.contact.models import ContactMessage
from apps.core.media import create_media_asset
from apps.core.models import AppearanceSettings, MediaAsset, Profile, Section, SiteSettings
from apps.core.testing import TempMediaMixin, image_file, mp4_file, pdf_file
from apps.portfolio.models import (
    Certification,
    Education,
    Experience,
    Project,
    ProjectImage,
    Skill,
    SkillCategory,
    SocialLink,
)

from . import urls as dashboard_urls

User = get_user_model()
PASSWORD = "a-Strong-test-pass-123"


class StaffTestCase(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("owner", password=PASSWORD, is_staff=True)
        cls.regular = User.objects.create_user("visitor", password=PASSWORD)

    def setUp(self):
        self.client.force_login(self.staff)


# --------------------------------------------------------------------------
# Access control
# --------------------------------------------------------------------------
class DashboardAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("owner", password=PASSWORD, is_staff=True)
        cls.regular = User.objects.create_user("visitor", password=PASSWORD)

    def all_protected_urls(self):
        public = {"login", "logout"}
        kwargs_for = {"pk": 1, "direction": "up", "field_name": "is_visible", "action": "load"}
        urls = []
        for pattern in dashboard_urls.urlpatterns:
            if not isinstance(pattern, URLPattern) or pattern.name in public:
                continue
            params = {k: v for k, v in kwargs_for.items() if f"<{k}>" in str(pattern.pattern) or f":{k}>" in str(pattern.pattern)}
            urls.append(reverse(f"dashboard:{pattern.name}", kwargs=params))
        return urls

    def test_every_dashboard_url_requires_login(self):
        urls = self.all_protected_urls()
        self.assertGreater(len(urls), 40)
        for url in urls:
            for method in (self.client.get, self.client.post):
                response = method(url)
                self.assertEqual(response.status_code, 302, url)
                self.assertIn(reverse("dashboard:login"), response["Location"], url)

    def test_every_dashboard_url_forbidden_for_non_staff(self):
        self.client.force_login(self.regular)
        for url in self.all_protected_urls():
            self.assertEqual(self.client.get(url).status_code, 403, url)
            self.assertEqual(self.client.post(url).status_code, 403, url)

    def test_staff_can_access_overview_with_real_counts(self):
        Project.objects.create(title="A", summary="x", status="published")
        Project.objects.create(title="B", summary="x", status="draft")
        ContactMessage.objects.create(name="n", email="e@example.com", subject="s", message="m" * 20)
        self.client.force_login(self.staff)
        response = self.client.get(reverse("dashboard:overview"))
        self.assertEqual(response.status_code, 200)
        stats = response.context["stats"]
        self.assertEqual((stats["projects_total"], stats["projects_published"], stats["projects_draft"]), (2, 1, 1))
        self.assertEqual(stats["messages_unread"], 1)
        self.assertIn("no-cache", response.headers["Cache-Control"])

    def test_django_admin_disabled_by_default(self):
        self.assertEqual(self.client.get("/django-admin/").status_code, 404)
        self.assertEqual(self.client.get("/admin/").status_code, 404)


class DashboardLoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("owner", password=PASSWORD, is_staff=True)
        cls.regular = User.objects.create_user("visitor", password=PASSWORD)

    def login(self, username, password):
        return self.client.post(reverse("dashboard:login"), {"username": username, "password": password})

    def test_login_page_renders_with_csrf(self):
        self.assertContains(self.client.get(reverse("dashboard:login")), "csrfmiddlewaretoken")

    def test_staff_login_succeeds_and_redirects(self):
        self.assertRedirects(self.login("owner", PASSWORD), reverse("dashboard:overview"))

    def test_non_staff_login_is_rejected(self):
        response = self.login("visitor", PASSWORD)
        self.assertContains(response, "does not have access")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_password_is_rejected(self):
        self.login("owner", "wrong")
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(AXES_FAILURE_LIMIT=3)
    def test_repeated_failures_lock_out_even_correct_password(self):
        for _ in range(3):
            self.login("owner", "wrong")
        response = self.login("owner", PASSWORD)
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Too many sign-in attempts", status_code=429)

    def test_logout_requires_post(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("dashboard:logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("dashboard:logout")), reverse("dashboard:login"))

    def test_password_change(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("dashboard:password_change"), {
            "old_password": PASSWORD, "new_password1": "Brand-new-pass-456", "new_password2": "Brand-new-pass-456",
        })
        self.assertRedirects(response, reverse("dashboard:overview"))
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password("Brand-new-pass-456"))


# --------------------------------------------------------------------------
# Profile, about, SEO, settings
# --------------------------------------------------------------------------
class SingletonPagesTests(StaffTestCase):
    def test_profile_edit_with_image_upload(self):
        data = {
            "full_name": "Muhammad Adnan", "logo_text": "MA", "title": "AI Engineer",
            "headline": "New headline", "intro": "Intro", "show_image_in_hero": "on",
            "availability_label": "Open to work", "show_availability": "on",
            "primary_cta_label": "Projects", "primary_cta_url": "#projects",
            "secondary_cta_label": "", "secondary_cta_url": "",
            "email": "adnan@example.com", "show_email": "on", "location": "Bahawalpur",
            "profile_image_upload": image_file("me.png"),
        }
        response = self.client.post(reverse("dashboard:profile"), data)
        self.assertRedirects(response, reverse("dashboard:profile"))
        profile = Profile.load()
        self.assertEqual(profile.headline, "New headline")
        self.assertIsNotNone(profile.profile_image)
        self.assertEqual(profile.profile_image.folder, "profile")
        home = self.client.get("/")
        self.assertContains(home, "New headline")
        self.assertContains(home, "mailto:adnan@example.com")
        self.assertContains(home, profile.profile_image.url)

    def test_profile_validation(self):
        response = self.client.post(reverse("dashboard:profile"), {
            "full_name": "", "logo_text": "MA", "title": "T", "headline": "H",
            "primary_cta_url": "javascript:alert(1)", "email": "not-an-email",
        })
        self.assertEqual(response.status_code, 400)
        form = response.context["form"]
        self.assertIn("full_name", form.errors)
        self.assertIn("primary_cta_url", form.errors)
        self.assertIn("email", form.errors)

    def test_about_edit(self):
        self.client.post(reverse("dashboard:about"), {"about": "Hello **world**"})
        self.assertContains(self.client.get("/"), "Hello <strong>world</strong>")

    def test_seo_edit_with_og_image(self):
        response = self.client.post(reverse("dashboard:seo"), {
            "site_title": "Adnan | AI", "meta_description": "Desc", "meta_keywords": "",
            "canonical_url": "https://adnan.example", "twitter_handle": "adnan_ai",
            "og_image_upload": image_file("og.png"),
        })
        self.assertRedirects(response, reverse("dashboard:seo"))
        site = SiteSettings.load()
        self.assertEqual(site.twitter_handle, "@adnan_ai")
        home = self.client.get("/")
        self.assertContains(home, "<title>Adnan | AI</title>")
        self.assertContains(home, f'content="https://adnan.example{site.og_image.url}"')

    def test_seo_rejects_bad_url(self):
        response = self.client.post(reverse("dashboard:seo"), {"site_title": "T", "canonical_url": "javascript:x"})
        self.assertEqual(response.status_code, 400)

    def test_general_settings(self):
        self.client.post(reverse("dashboard:settings"), {
            "contact_success_message": "Thanks!", "projects_visible_initially": 3,
            "show_skill_proficiency": "on", "footer_text": "Built by me.",
        })
        site = SiteSettings.load()
        self.assertFalse(site.contact_form_enabled)
        self.assertTrue(site.show_skill_proficiency)
        self.assertContains(self.client.get("/"), "Built by me.")

    def test_sample_content_actions(self):
        self.client.post(reverse("dashboard:sample_content", args=["load"]))
        self.assertEqual(Project.objects.filter(is_sample=True).count(), 6)
        self.client.post(reverse("dashboard:sample_content", args=["remove"]))
        self.assertEqual(Project.objects.filter(is_sample=True).count(), 0)


# --------------------------------------------------------------------------
# Generic CRUD modules
# --------------------------------------------------------------------------
class ExperienceCrudTests(StaffTestCase):
    def test_full_crud_cycle(self):
        create = self.client.post(reverse("dashboard:experience_create"), {
            "role": "AI Engineering Intern", "company": "BARAKode", "employment_type": "internship",
            "start_date": "2025-06-01", "description": "Built **agents**.",
            "technologies_text": "Python, n8n", "is_published": "on", "order": 0,
        })
        self.assertRedirects(create, reverse("dashboard:experience_list"))
        exp = Experience.objects.get()
        self.assertEqual(sorted(t.name for t in exp.technologies.all()), ["Python", "n8n"])
        self.assertContains(self.client.get(reverse("dashboard:experience_list")), "AI Engineering Intern")
        self.assertContains(self.client.get("/"), "AI Engineering Intern")

        self.client.post(reverse("dashboard:experience_edit", args=[exp.pk]), {
            "role": "AI Engineer", "company": "BARAKode", "employment_type": "full_time",
            "technologies_text": "Python", "order": 0,
        })
        exp.refresh_from_db()
        self.assertEqual(exp.role, "AI Engineer")
        self.assertFalse(exp.is_published)
        self.assertEqual(exp.technologies.count(), 1)

        self.client.post(reverse("dashboard:experience_toggle", args=[exp.pk, "is_published"]))
        exp.refresh_from_db()
        self.assertTrue(exp.is_published)

        self.assertContains(self.client.get(reverse("dashboard:experience_delete", args=[exp.pk])), "Yes, delete it")
        self.client.post(reverse("dashboard:experience_delete", args=[exp.pk]))
        self.assertFalse(Experience.objects.exists())

    def test_validation_errors_shown(self):
        response = self.client.post(reverse("dashboard:experience_create"), {
            "role": "", "company": "X", "employment_type": "internship",
            "start_date": "2025-06-01", "end_date": "2025-01-01", "order": 0,
        })
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "End date cannot be before the start date", status_code=400)
        self.assertContains(response, "Please correct the errors below.", status_code=400)

    def test_editing_clears_sample_flag(self):
        exp = Experience.objects.create(company="Sample Co", role="Role", is_sample=True)
        self.client.post(reverse("dashboard:experience_edit", args=[exp.pk]), {
            "role": "Role", "company": "Sample Co", "employment_type": "internship", "order": 0, "is_published": "on",
        })
        exp.refresh_from_db()
        self.assertFalse(exp.is_sample)

    def test_search_filter_and_move(self):
        a = Experience.objects.create(company="Alpha", role="R1", order=0)
        b = Experience.objects.create(company="Beta", role="R2", order=1, is_published=False)
        response = self.client.get(reverse("dashboard:experience_list"), {"q": "alpha"})
        self.assertContains(response, "Alpha")
        self.assertNotContains(response, "Beta")
        response = self.client.get(reverse("dashboard:experience_list"), {"visibility": "hidden"})
        self.assertContains(response, "Beta")
        self.assertNotContains(response, "Alpha")
        self.client.post(reverse("dashboard:experience_move", args=[b.pk, "up"]))
        self.assertEqual(list(Experience.objects.order_by("order").values_list("pk", flat=True)), [b.pk, a.pk])

    def test_next_parameter_cannot_redirect_offsite(self):
        exp = Experience.objects.create(company="A", role="R")
        response = self.client.post(reverse("dashboard:experience_toggle", args=[exp.pk, "is_published"]),
                                    {"next": "https://evil.example/"})
        self.assertRedirects(response, reverse("dashboard:experience_list"), fetch_redirect_response=False)

    def test_unknown_toggle_field_404(self):
        exp = Experience.objects.create(company="A", role="R")
        self.assertEqual(self.client.post(reverse("dashboard:experience_toggle", args=[exp.pk, "is_sample"])).status_code, 404)


class OtherCrudTests(StaffTestCase):
    def test_education_crud(self):
        self.client.post(reverse("dashboard:education_create"), {
            "degree": "BS", "field_of_study": "Artificial Intelligence", "institution": "IUB",
            "start_date": "2023-02-01", "end_date": "2027-01-31", "is_current": "on", "is_visible": "on", "order": 0,
        })
        edu = Education.objects.get()
        self.assertContains(self.client.get("/"), "Jan 2027 (expected)")
        self.client.post(reverse("dashboard:education_delete", args=[edu.pk]))
        self.assertFalse(Education.objects.exists())

    def test_certification_crud_with_image(self):
        self.client.post(reverse("dashboard:certification_create"), {
            "title": "Deep Learning Specialization", "kind": "certification", "issuer": "Org",
            "credential_url": "https://example.com/verify", "is_visible": "on", "order": 0,
            "image_upload": image_file("badge.png"),
        })
        cert = Certification.objects.get()
        self.assertIsNotNone(cert.image)
        self.assertContains(self.client.get("/"), "Deep Learning Specialization")

    def test_social_link_crud_and_email_normalisation(self):
        self.client.post(reverse("dashboard:sociallink_create"), {
            "platform": "email", "url": "me@example.com", "is_visible": "on", "order": 0,
        })
        link = SocialLink.objects.get()
        self.assertEqual(link.url, "mailto:me@example.com")
        response = self.client.post(reverse("dashboard:sociallink_create"), {
            "platform": "website", "url": "javascript:alert(1)", "order": 1,
        })
        self.assertEqual(response.status_code, 400)

    def test_skills_and_categories(self):
        self.client.post(reverse("dashboard:skillcategory_create"), {"name": "Automation", "is_visible": "on", "order": 0})
        cat = SkillCategory.objects.get()
        self.assertContains(self.client.get(reverse("dashboard:skill_create") + f"?category={cat.pk}"), f'value="{cat.pk}" selected')
        self.client.post(reverse("dashboard:skill_create"), {"name": "n8n", "category": cat.pk, "is_visible": "on", "order": 0})
        self.client.post(reverse("dashboard:skill_create"), {"name": "Make", "category": cat.pk, "proficiency": 80, "is_visible": "on", "order": 1})
        self.assertEqual(cat.skills.count(), 2)
        duplicate = self.client.post(reverse("dashboard:skill_create"), {"name": "N8N", "category": cat.pk, "order": 2})
        self.assertEqual(duplicate.status_code, 400)
        bad = self.client.post(reverse("dashboard:skill_create"), {"name": "X", "category": cat.pk, "proficiency": 150, "order": 2})
        self.assertEqual(bad.status_code, 400)
        page = self.client.get(reverse("dashboard:skills"))
        self.assertContains(page, "n8n")
        self.assertContains(page, "80%")
        self.assertContains(self.client.get("/"), "Automation")
        self.client.post(reverse("dashboard:skillcategory_delete", args=[cat.pk]))
        self.assertFalse(Skill.objects.exists())


# --------------------------------------------------------------------------
# Projects
# --------------------------------------------------------------------------
class ProjectDashboardTests(StaffTestCase):
    def base_data(self, **extra):
        data = {
            "title": "Document Intelligence RAG", "slug": "", "summary": "Answers from your docs.",
            "category": "Generative AI", "overview": "## Overview\nDetails", "technologies_text": "Python, LangChain",
            "video_type": "none", "github_url": "https://github.com/example/repo", "live_url": "",
            "case_study_url": "", "case_study_label": "Case study", "order": 0,
        }
        data.update(extra)
        return data

    def test_create_draft_with_cover_and_screenshots(self):
        response = self.client.post(reverse("dashboard:project_create"), self.base_data(
            _action="draft", cover_upload=image_file("cover.png"),
            new_screenshots=[image_file("s1.png"), image_file("s2.jpg", fmt="JPEG")],
        ))
        project = Project.objects.get()
        self.assertRedirects(response, reverse("dashboard:project_edit", args=[project.pk]))
        self.assertEqual(project.slug, "document-intelligence-rag")
        self.assertEqual(project.status, "draft")
        self.assertIsNotNone(project.cover)
        self.assertEqual(project.images.count(), 2)
        self.assertEqual(project.technologies.count(), 2)
        # Draft: public 404, staff preview 200
        self.assertEqual(self.client.get(project.get_absolute_url()).status_code, 404)
        preview = self.client.get(reverse("dashboard:project_preview", args=[project.pk]))
        self.assertContains(preview, "Visitors cannot see this page")
        self.assertEqual(preview["X-Robots-Tag"], "noindex, nofollow")

    def test_publish_unpublish_feature(self):
        project = Project.objects.create(title="P", summary="x")
        self.client.post(reverse("dashboard:project_status", args=[project.pk]), {"status": "published"})
        project.refresh_from_db()
        self.assertTrue(project.is_published)
        self.assertEqual(self.client.get(project.get_absolute_url()).status_code, 200)
        self.client.post(reverse("dashboard:project_toggle", args=[project.pk, "is_featured"]))
        self.assertTrue(Project.objects.get(pk=project.pk).is_featured)
        self.client.post(reverse("dashboard:project_status", args=[project.pk]), {"status": "draft"})
        self.assertEqual(self.client.get(project.get_absolute_url()).status_code, 404)

    def test_save_and_publish_action(self):
        self.client.post(reverse("dashboard:project_create"), self.base_data(_action="publish"))
        self.assertTrue(Project.objects.get().is_published)

    def test_save_and_preview_action(self):
        response = self.client.post(reverse("dashboard:project_create"), self.base_data(_action="preview"))
        self.assertRedirects(response, reverse("dashboard:project_preview", args=[Project.objects.get().pk]))

    def test_external_video(self):
        self.client.post(reverse("dashboard:project_create"), self.base_data(
            _action="publish", video_type="external", video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ"))
        project = Project.objects.get()
        self.assertContains(self.client.get(project.get_absolute_url()), "youtube-nocookie.com/embed/dQw4w9WgXcQ")

    def test_external_video_rejects_iframe_html(self):
        response = self.client.post(reverse("dashboard:project_create"), self.base_data(
            video_type="external", video_url='<iframe src="https://evil.com"></iframe>'))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Project.objects.exists())

    def test_local_video_upload_with_poster(self):
        self.client.post(reverse("dashboard:project_create"), self.base_data(
            _action="publish", video_type="local", video_upload=mp4_file(), video_poster_upload=image_file("poster.png")))
        project = Project.objects.get()
        self.assertTrue(project.video.is_video)
        self.assertIsNotNone(project.video_poster)
        response = self.client.get(project.get_absolute_url())
        self.assertContains(response, "<video")
        self.assertContains(response, f'poster="{project.video_poster.url}"')

    def test_local_video_requires_file(self):
        response = self.client.post(reverse("dashboard:project_create"), self.base_data(video_type="local"))
        self.assertEqual(response.status_code, 400)

    def test_invalid_upload_rejected(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        response = self.client.post(reverse("dashboard:project_create"), self.base_data(
            cover_upload=SimpleUploadedFile("cover.png", b"not an image")))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(MediaAsset.objects.exists())

    def test_screenshot_management(self):
        project = Project.objects.create(title="P", summary="x")
        self.client.post(reverse("dashboard:project_screenshots_add", args=[project.pk]), {
            "add-files": [image_file("a.png"), image_file("b.png"), image_file("c.png")],
        })
        images = list(project.images.order_by("order"))
        self.assertEqual(len(images), 3)
        library_asset = create_media_asset(image_file("lib.png"), "image")
        self.client.post(reverse("dashboard:project_screenshots_add", args=[project.pk]), {"add-library_assets": [library_asset.pk]})
        self.assertEqual(project.images.count(), 4)

        def formset_data(**overrides):
            current = list(project.images.order_by("order", "pk"))
            data = {"shots-TOTAL_FORMS": len(current), "shots-INITIAL_FORMS": len(current),
                    "shots-MIN_NUM_FORMS": 0, "shots-MAX_NUM_FORMS": 1000}
            for i, img in enumerate(current):
                data.update({f"shots-{i}-id": img.pk, f"shots-{i}-caption": img.caption,
                             f"shots-{i}-alt_text": img.alt_text, f"shots-{i}-order": img.order})
            data.update(overrides)
            return data

        first, last = images[0], project.images.order_by("order", "pk").last()
        self.client.post(reverse("dashboard:project_screenshots", args=[project.pk]), formset_data(**{
            "shots-0-caption": "Upload screen", "shots-0-alt_text": "The upload form",
        }))
        first.refresh_from_db()
        self.assertEqual(first.caption, "Upload screen")

        self.client.post(reverse("dashboard:project_screenshots", args=[project.pk]), formset_data(move=f"{last.pk}:up"))
        order = list(project.images.order_by("order", "pk").values_list("pk", flat=True))
        self.assertEqual(order.index(last.pk), 2)

        old_asset = first.asset
        self.client.post(reverse("dashboard:project_screenshots", args=[project.pk]),
                         formset_data(**{"shots-0-replace_file": image_file("new.png")}))
        first.refresh_from_db()
        self.assertNotEqual(first.asset_id, old_asset.pk)

        remove_index = list(project.images.order_by("order", "pk")).index(first)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("dashboard:project_screenshots", args=[project.pk]),
                             formset_data(**{f"shots-{remove_index}-DELETE": "on", "delete_removed_files": "1"}))
        self.assertEqual(project.images.count(), 3)
        self.assertFalse(ProjectImage.objects.filter(pk=first.pk).exists())

    def test_delete_project_with_media(self):
        project = Project.objects.create(title="P", summary="x", cover=create_media_asset(image_file(), "image"))
        shared = create_media_asset(image_file(), "image")
        Profile.objects.filter(pk=1).update(profile_image=shared)
        ProjectImage.objects.create(project=project, asset=shared)
        self.client.post(reverse("dashboard:project_delete", args=[project.pk]), {"delete_media": "1"})
        self.assertFalse(Project.objects.exists())
        self.assertEqual(list(MediaAsset.objects.values_list("pk", flat=True)), [shared.pk])

    def test_project_list_filters(self):
        Project.objects.create(title="Published one", summary="x", status="published")
        Project.objects.create(title="Draft one", summary="x", status="draft")
        response = self.client.get(reverse("dashboard:project_list"), {"status": "draft"})
        self.assertContains(response, "Draft one")
        self.assertNotContains(response, "Published one")


# --------------------------------------------------------------------------
# Sections & appearance
# --------------------------------------------------------------------------
class SectionsAndAppearanceTests(StaffTestCase):
    def section_payload(self, **overrides):
        sections = list(Section.objects.all())
        data = {"form-TOTAL_FORMS": len(sections), "form-INITIAL_FORMS": len(sections),
                "form-MIN_NUM_FORMS": 0, "form-MAX_NUM_FORMS": 1000}
        for i, s in enumerate(sections):
            data.update({f"form-{i}-id": s.pk, f"form-{i}-nav_label": s.nav_label, f"form-{i}-heading": s.heading,
                         f"form-{i}-intro": s.intro, f"form-{i}-order": s.order})
            if s.is_enabled:
                data[f"form-{i}-is_enabled"] = "on"
            if s.show_in_nav:
                data[f"form-{i}-show_in_nav"] = "on"
        data.update(overrides)
        return data, sections

    def test_disable_rename_and_reorder_sections(self):
        data, sections = self.section_payload()
        about_index = next(i for i, s in enumerate(sections) if s.key == "about")
        data.pop(f"form-{about_index}-is_enabled")
        data[f"form-{about_index}-heading"] = "Who I am"
        self.assertRedirects(self.client.post(reverse("dashboard:sections"), data), reverse("dashboard:sections"))
        about = Section.objects.get(key="about")
        self.assertFalse(about.is_enabled)
        self.assertNotContains(self.client.get("/"), 'id="about"')

        contact = Section.objects.get(key="contact")
        data, _ = self.section_payload(move=f"{contact.pk}:up")
        self.client.post(reverse("dashboard:sections"), data)
        keys = list(Section.objects.order_by("order").values_list("key", flat=True))
        self.assertEqual(keys[0], "hero")
        self.assertLess(keys.index("contact"), keys.index("certifications"))

    def test_hero_cannot_be_disabled(self):
        data, sections = self.section_payload()
        hero_index = next(i for i, s in enumerate(sections) if s.key == "hero")
        data.pop(f"form-{hero_index}-is_enabled", None)
        data[f"form-{hero_index}-order"] = 99
        self.client.post(reverse("dashboard:sections"), data)
        hero = Section.objects.get(key="hero")
        self.assertTrue(hero.is_enabled)
        self.assertEqual(hero.order, 0)

    def appearance_payload(self, **overrides):
        appearance = AppearanceSettings.load()
        from django.forms.models import model_to_dict

        data = {k: v for k, v in model_to_dict(appearance).items() if k != "id"}
        for key in ("allow_visitor_toggle", "enable_animations", "enable_hover_effects"):
            if data[key]:
                data[key] = "on"
            else:
                data.pop(key)
        data.update(overrides)
        return data

    def test_appearance_saved_and_applied(self):
        response = self.client.post(reverse("dashboard:appearance"), self.appearance_payload(
            dark_accent="#FF8FAB", default_mode="light", font_family="serif", content_width=1000))
        self.assertRedirects(response, reverse("dashboard:appearance"))
        appearance = AppearanceSettings.load()
        self.assertEqual(appearance.dark_accent, "#ff8fab")
        home = self.client.get("/")
        self.assertContains(home, "--color-accent:#ff8fab")
        self.assertContains(home, 'data-theme="light"')
        self.assertContains(home, "Georgia")

    def test_invalid_colour_rejected(self):
        response = self.client.post(reverse("dashboard:appearance"), self.appearance_payload(
            dark_accent="red;}body{display:none"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(AppearanceSettings.load().dark_accent, "#64ffda")

    def test_low_contrast_warning(self):
        response = self.client.post(reverse("dashboard:appearance"),
                                    self.appearance_payload(dark_text="#0b1a30"), follow=True)
        self.assertContains(response, "low contrast")

    def test_visitor_toggle_can_be_disabled(self):
        data = self.appearance_payload()
        data.pop("allow_visitor_toggle")
        self.client.post(reverse("dashboard:appearance"), data)
        home = self.client.get("/")
        self.assertContains(home, 'data-allow-toggle="off"')
        self.assertNotContains(home, "data-theme-toggle")

    def test_reset_and_preview(self):
        appearance = AppearanceSettings.load()
        appearance.dark_bg = "#000000"
        appearance.save()
        self.client.post(reverse("dashboard:appearance_reset"))
        self.assertEqual(AppearanceSettings.load().dark_bg, "#0a192f")
        preview = self.client.get(reverse("dashboard:appearance_preview"))
        self.assertEqual(preview["X-Frame-Options"], "SAMEORIGIN")
        self.assertIn("frame-ancestors 'self'", preview["Content-Security-Policy"])


# --------------------------------------------------------------------------
# Media library, resume, messages, backup
# --------------------------------------------------------------------------
class MediaLibraryTests(StaffTestCase):
    def test_upload_multiple_and_search(self):
        response = self.client.post(reverse("dashboard:media_list"), {"files": [image_file("diagram.png"), mp4_file("walkthrough.mp4")]})
        self.assertRedirects(response, reverse("dashboard:media_list"))
        self.assertEqual(MediaAsset.objects.filter(kind="image").count(), 1)
        self.assertEqual(MediaAsset.objects.filter(kind="video").count(), 1)
        listing = self.client.get(reverse("dashboard:media_list"), {"q": "diagram"})
        self.assertContains(listing, "diagram.png")
        self.assertNotContains(listing, "walkthrough.mp4")
        videos = self.client.get(reverse("dashboard:media_list"), {"kind": "video"})
        self.assertContains(videos, "walkthrough.mp4")

    def test_invalid_upload_reports_errors(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        response = self.client.post(reverse("dashboard:media_list"), {"files": [SimpleUploadedFile("x.exe", b"MZ")]})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(MediaAsset.objects.exists())

    def test_in_use_media_cannot_be_deleted(self):
        asset = create_media_asset(image_file(), "image")
        project = Project.objects.create(title="Uses it", summary="x", cover=asset)
        detail = self.client.get(reverse("dashboard:media_detail", args=[asset.pk]))
        self.assertContains(detail, "Uses it")
        self.client.post(reverse("dashboard:media_delete", args=[asset.pk]))
        self.assertTrue(MediaAsset.objects.filter(pk=asset.pk).exists())
        project.cover = None
        project.save()
        self.client.post(reverse("dashboard:media_delete", args=[asset.pk]))
        self.assertFalse(MediaAsset.objects.filter(pk=asset.pk).exists())

    def test_edit_and_replace(self):
        asset = create_media_asset(image_file(), "image")
        self.client.post(reverse("dashboard:media_detail", args=[asset.pk]), {"details": "1", "title": "Arch", "alt_text": "Architecture"})
        asset.refresh_from_db()
        self.assertEqual(asset.alt_text, "Architecture")
        old = asset.file.name
        self.client.post(reverse("dashboard:media_detail", args=[asset.pk]), {"replace": "1", "file": image_file("v2.png")})
        asset.refresh_from_db()
        self.assertNotEqual(asset.file.name, old)
        bad = self.client.post(reverse("dashboard:media_detail", args=[asset.pk]), {"replace": "1", "file": mp4_file()})
        self.assertEqual(bad.status_code, 400)

    def test_usage_filter(self):
        used = create_media_asset(image_file("used.png"), "image")
        create_media_asset(image_file("spare.png"), "image")
        Project.objects.create(title="P", summary="x", cover=used)
        response = self.client.get(reverse("dashboard:media_list"), {"usage": "unused"})
        self.assertContains(response, "spare.png")
        self.assertNotContains(response, "used.png")


class ResumeTests(StaffTestCase):
    def test_upload_download_replace_remove(self):
        response = self.client.post(reverse("dashboard:resume"), {"upload": "1", "file": pdf_file("My CV.pdf")})
        self.assertRedirects(response, reverse("dashboard:resume"))
        site = SiteSettings.load()
        self.assertEqual(site.resume_original_name, "My CV.pdf")
        self.assertTrue(site.resume.name.startswith("resume/"))
        self.assertContains(self.client.get("/"), 'href="/resume/"')

        self.client.logout()
        download = self.client.get("/resume/")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download["Content-Type"], "application/pdf")
        self.assertIn('attachment; filename="muhammad-adnan-resume.pdf"', download["Content-Disposition"])
        self.assertTrue(b"".join(download.streaming_content).startswith(b"%PDF-"))

        self.client.force_login(self.staff)
        old_name = site.resume.name
        self.client.post(reverse("dashboard:resume"), {"upload": "1", "file": pdf_file("v2.pdf")})
        site.refresh_from_db()
        self.assertNotEqual(site.resume.name, old_name)
        self.assertFalse(site.resume.storage.exists(old_name))

        self.client.post(reverse("dashboard:resume"), {"visibility": "1"})
        self.assertNotContains(self.client.get("/"), 'href="/resume/"')
        self.assertEqual(self.client.get("/resume/").status_code, 404)

        self.client.post(reverse("dashboard:resume_remove"))
        site.refresh_from_db()
        self.assertFalse(site.resume)

    def test_non_pdf_rejected(self):
        response = self.client.post(reverse("dashboard:resume"), {"upload": "1", "file": image_file("cv.pdf")})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(SiteSettings.load().resume)


class MessageTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.msg = ContactMessage.objects.create(name="Jane", email="jane@example.com", subject="Role at Acme", message="Hello there, let's talk.")
        ContactMessage.objects.create(name="Bob", email="bob@example.com", subject="Freelance", message="Need an n8n workflow.", is_read=True)

    def test_list_search_filter(self):
        response = self.client.get(reverse("dashboard:message_list"))
        self.assertContains(response, "Role at Acme")
        self.assertContains(response, "Freelance")
        unread = self.client.get(reverse("dashboard:message_list"), {"status": "unread"})
        self.assertContains(unread, "Role at Acme")
        self.assertNotContains(unread, "Freelance")
        search = self.client.get(reverse("dashboard:message_list"), {"q": "n8n"})
        self.assertContains(search, "Freelance")
        self.assertNotContains(search, "Role at Acme")

    def test_detail_marks_read_and_toggle(self):
        self.assertContains(self.client.get(reverse("dashboard:message_detail", args=[self.msg.pk])), "Hello there")
        self.msg.refresh_from_db()
        self.assertTrue(self.msg.is_read)
        self.client.post(reverse("dashboard:message_toggle_read", args=[self.msg.pk]))
        self.msg.refresh_from_db()
        self.assertFalse(self.msg.is_read)
        self.client.post(reverse("dashboard:message_mark_all_read"))
        self.assertFalse(ContactMessage.objects.filter(is_read=False).exists())

    def test_delete_with_confirmation(self):
        self.assertContains(self.client.get(reverse("dashboard:message_delete", args=[self.msg.pk])), "Yes, delete it")
        self.assertTrue(ContactMessage.objects.filter(pk=self.msg.pk).exists())
        self.client.post(reverse("dashboard:message_delete", args=[self.msg.pk]))
        self.assertFalse(ContactMessage.objects.filter(pk=self.msg.pk).exists())


class BackupTests(TempMediaMixin, TransactionTestCase):
    """TransactionTestCase: the backup must run outside a wrapping test transaction."""

    def setUp(self):
        self.staff = User.objects.create_user("owner", password=PASSWORD, is_staff=True)
        self.client.force_login(self.staff)

    def test_backup_is_valid_sqlite_with_data(self):
        Project.objects.create(title="Backed up project", summary="x")
        response = self.client.post(reverse("dashboard:backup"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertTrue(response.content.startswith(b"SQLite format 3\x00"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backup.sqlite3"
            path.write_bytes(response.content)
            con = sqlite3.connect(path)
            try:
                self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                titles = [r[0] for r in con.execute("SELECT title FROM portfolio_project")]
            finally:
                con.close()
        self.assertEqual(titles, ["Backed up project"])

    def test_backup_page_explains_media(self):
        self.assertContains(self.client.get(reverse("dashboard:backup")), "not</strong> inside the database backup")


class ContactSettingsDashboardTests(StaffTestCase):
    def profile_payload(self, **extra):
        data = {"full_name": "Muhammad Adnan", "logo_text": "MA", "title": "AI Engineer", "headline": "H",
                "email": "adnan@example.com", "show_email": "on", "location": "Bahawalpur, Pakistan",
                "whatsapp_message": "Hi   Adnan,\n let's talk", "show_whatsapp": "on"}
        data.update(extra)
        return data

    def test_whatsapp_number_saved_in_wa_me_format(self):
        response = self.client.post(reverse("dashboard:profile"), self.profile_payload(whatsapp_number="+92 300-123 4567"))
        self.assertRedirects(response, reverse("dashboard:profile"))
        profile = Profile.load()
        self.assertEqual(profile.whatsapp_number, "923001234567")
        self.assertEqual(profile.whatsapp_message, "Hi Adnan, let's talk")
        self.assertContains(self.client.get(reverse("dashboard:profile")), 'value="+923001234567"')
        self.assertContains(self.client.get("/"), "https://wa.me/923001234567?text=Hi%20Adnan%2C%20let%27s%20talk")

    def test_local_whatsapp_number_rejected(self):
        response = self.client.post(reverse("dashboard:profile"), self.profile_payload(whatsapp_number="0300 1234567"))
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "country code", status_code=400)

    def test_whatsapp_can_be_hidden(self):
        data = self.profile_payload(whatsapp_number="+923001234567")
        data.pop("show_whatsapp")
        self.client.post(reverse("dashboard:profile"), data)
        self.assertNotContains(self.client.get("/"), "wa.me")

    def settings_payload(self, **extra):
        data = {"contact_form_enabled": "on", "contact_success_message": "Thanks!",
                "projects_visible_initially": 6, "footer_text": "x", "show_sample_badges": "on"}
        data.update(extra)
        return data

    def test_notification_recipient_saved_and_validated(self):
        self.client.post(reverse("dashboard:settings"), self.settings_payload(contact_notify_email="me@example.com"))
        self.assertEqual(SiteSettings.load().contact_notify_email, "me@example.com")
        bad = self.client.post(reverse("dashboard:settings"), self.settings_payload(contact_notify_email="nope"))
        self.assertEqual(bad.status_code, 400)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="smtp.gmail.com",
                       EMAIL_HOST_USER="me@gmail.com", EMAIL_HOST_PASSWORD="topsecretapppass")
    def test_settings_page_shows_status_but_never_password(self):
        response = self.client.get(reverse("dashboard:settings"))
        self.assertContains(response, "smtp.gmail.com")
        self.assertContains(response, "Set (hidden)")
        self.assertNotContains(response, "topsecretapppass")
        self.assertNotContains(self.client.get("/"), "topsecretapppass")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_send_test_email(self):
        from django.core import mail

        response = self.client.post(reverse("dashboard:send_test_email"), follow=True)
        self.assertContains(response, "Set a notification email address first")
        SiteSettings.objects.filter(pk=1).update(contact_notify_email="me@example.com")
        response = self.client.post(reverse("dashboard:send_test_email"), follow=True)
        self.assertContains(response, "Test email sent to me@example.com")
        self.assertEqual(mail.outbox[-1].to, ["me@example.com"])

    def test_send_test_email_failure_reported(self):
        from unittest import mock

        SiteSettings.objects.filter(pk=1).update(contact_notify_email="me@example.com")
        with mock.patch("apps.contact.services.send_test_email", side_effect=OSError("Connection refused")):
            response = self.client.post(reverse("dashboard:send_test_email"), follow=True)
        self.assertContains(response, "failed")
        self.assertContains(response, "Connection refused")

    def test_social_link_contact_toggle(self):
        link = SocialLink.objects.create(platform="linkedin", url="https://linkedin.com/in/x")
        self.client.post(reverse("dashboard:sociallink_toggle", args=[link.pk, "show_in_contact"]))
        link.refresh_from_db()
        self.assertFalse(link.show_in_contact)

    def test_failed_notification_visible_on_message(self):
        msg = ContactMessage.objects.create(name="A", email="a@example.com", subject="Hi", message="x" * 20,
                                            notification_status="failed", notification_error="SMTPAuthenticationError: 535")
        self.assertContains(self.client.get(reverse("dashboard:message_list")), "Email failed")
        detail = self.client.get(reverse("dashboard:message_detail", args=[msg.pk]))
        self.assertContains(detail, "safely stored")
        self.assertContains(detail, "SMTPAuthenticationError")


class ProjectSectionsDashboardTests(StaffTestCase):
    def data(self, **extra):
        data = {"title": "Sections Project", "slug": "", "summary": "Short.", "category": "AI",
                "technologies_text": "Python", "video_type": "none", "case_study_label": "Case study",
                "order": 0, "_action": "publish"}
        data.update(extra)
        return data

    def test_form_has_three_rich_text_fields(self):
        response = self.client.get(reverse("dashboard:project_create"))
        for field in ("overview", "problem_statement", "proposed_solution"):
            self.assertContains(response, f'name="{field}"')
        self.assertEqual(response.content.decode().count("data-rich-editor"), 3)
        self.assertContains(response, "01. Overview")
        self.assertContains(response, "rich-editor.js")
        self.assertNotContains(response, 'name="description"')

    def test_create_edit_and_clear_sections(self):
        self.client.post(reverse("dashboard:project_create"), self.data(
            overview="What it is.", problem_statement="Why it was needed.", proposed_solution="How it works."))
        project = Project.objects.get()
        self.assertEqual((project.overview, project.problem_statement, project.proposed_solution),
                         ("What it is.", "Why it was needed.", "How it works."))
        page = self.client.get(project.get_absolute_url())
        for text in ("What it is.", "Why it was needed.", "How it works."):
            self.assertContains(page, text)

        self.client.post(reverse("dashboard:project_edit", args=[project.pk]), self.data(
            _action="save", overview="Updated overview.", problem_statement="", proposed_solution="How it works now."))
        project.refresh_from_db()
        self.assertEqual(project.overview, "Updated overview.")
        self.assertEqual(project.problem_statement, "")
        page = self.client.get(project.get_absolute_url())
        self.assertContains(page, "Updated overview.")
        self.assertNotContains(page, 'href="#problem-statement"')
        self.assertContains(page, 'href="#proposed-solution"')

    def test_all_sections_optional(self):
        response = self.client.post(reverse("dashboard:project_create"), self.data())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Project.objects.get().detail_sections, [])

    def test_markdown_preview_endpoint(self):
        url = reverse("dashboard:markdown_preview")
        response = self.client.post(url, {"text": "## Title\n\n**bold** <script>alert(1)</script>"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<h3>Title</h3>")
        self.assertContains(response, "<strong>bold</strong>")
        self.assertNotContains(response, "<script")
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(url, {"text": "x"}).status_code, 302)

    def test_inline_image_upload(self):
        url = reverse("dashboard:inline_image_upload")
        response = self.client.post(url, {"file": image_file("system-diagram.png")})
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertTrue(body["url"].startswith("/media/projects/"))
        self.assertEqual(body["alt"], "system diagram")
        self.assertTrue(MediaAsset.objects.filter(pk=body["id"]).exists())
        from django.core.files.uploadedfile import SimpleUploadedFile

        bad = self.client.post(url, {"file": SimpleUploadedFile("x.png", b"not an image")})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("error", bad.json())
        self.assertEqual(self.client.post(url).status_code, 400)
        self.client.force_login(self.regular)
        self.assertEqual(self.client.post(url, {"file": image_file()}).status_code, 403)

    def test_image_used_in_section_cannot_be_deleted(self):
        asset = create_media_asset(image_file(), "image")
        Project.objects.create(title="Uses inline", summary="x", proposed_solution=f"![d]({asset.url})")
        self.assertContains(self.client.get(reverse("dashboard:media_detail", args=[asset.pk])), "image in text")
        self.client.post(reverse("dashboard:media_delete", args=[asset.pk]))
        self.assertTrue(MediaAsset.objects.filter(pk=asset.pk).exists())

    def test_project_search_includes_sections(self):
        Project.objects.create(title="Findable", summary="x", problem_statement="unique-needle-phrase")
        response = self.client.get(reverse("dashboard:project_list"), {"q": "unique-needle"})
        self.assertContains(response, "Findable")
