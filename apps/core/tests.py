from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from . import themes
from .embeds import parse_video_url
from .media import create_media_asset, replace_media_file
from .models import AppearanceSettings, MediaAsset, Profile, Section, SiteSettings
from .security import get_client_ip
from .testing import TempMediaMixin, image_file, mp4_file, pdf_file
from .text import plain_text, render_markdown
from .validators import (
    validate_image_upload,
    validate_link_target,
    validate_pdf_upload,
    validate_video_upload,
)


class HealthAndInfraTests(TestCase):
    def test_healthz_ok(self):
        response = self.client.get(reverse("core:healthz"))
        self.assertEqual(response.json(), {"status": "ok"})

    def test_healthz_rejects_post(self):
        self.assertEqual(self.client.post(reverse("core:healthz")).status_code, 405)

    def test_database_is_sqlite_with_foreign_keys(self):
        self.assertEqual(connection.vendor, "sqlite")
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA foreign_keys")
            self.assertEqual(cursor.fetchone()[0], 1)

    def test_initial_rows_created_by_migrations(self):
        self.assertTrue(Profile.objects.filter(pk=1).exists())
        self.assertTrue(SiteSettings.objects.filter(pk=1).exists())
        self.assertTrue(AppearanceSettings.objects.filter(pk=1).exists())
        self.assertEqual(Section.objects.count(), len(Section.DEFAULTS))


class ClientIpTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_uses_remote_addr_without_proxies(self):
        request = self.factory.get("/", REMOTE_ADDR="10.0.0.5", HTTP_X_FORWARDED_FOR="1.2.3.4")
        self.assertEqual(get_client_ip(request), "10.0.0.5")

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_ignores_spoofed_left_entries_behind_one_proxy(self):
        request = self.factory.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.7")
        self.assertEqual(get_client_ip(request), "203.0.113.7")


class UploadValidatorTests(SimpleTestCase):
    def test_valid_images_accepted(self):
        for fmt, name in (("PNG", "a.png"), ("JPEG", "a.jpg"), ("WEBP", "a.webp")):
            validate_image_upload(image_file(name, fmt=fmt))

    def test_wrong_extension_rejected(self):
        with self.assertRaises(ValidationError):
            validate_image_upload(SimpleUploadedFile("a.gif", b"GIF89a"))

    def test_fake_image_rejected(self):
        with self.assertRaises(ValidationError):
            validate_image_upload(SimpleUploadedFile("evil.png", b"<script>alert(1)</script>"))

    def test_extension_content_mismatch_rejected(self):
        with self.assertRaises(ValidationError):
            validate_image_upload(image_file("photo.jpg", fmt="PNG"))

    @override_settings(MAX_IMAGE_UPLOAD_MB=0)
    def test_size_limit(self):
        with self.assertRaises(ValidationError):
            validate_image_upload(image_file())

    def test_video_validation(self):
        validate_video_upload(mp4_file())
        with self.assertRaises(ValidationError):
            validate_video_upload(SimpleUploadedFile("x.mp4", b"not really a video at all"))
        with self.assertRaises(ValidationError):
            validate_video_upload(SimpleUploadedFile("x.mov", b"\x00\x00\x00\x18ftypqt  "))

    def test_pdf_validation(self):
        validate_pdf_upload(pdf_file())
        with self.assertRaises(ValidationError):
            validate_pdf_upload(SimpleUploadedFile("cv.pdf", b"MZ\x90\x00 executable"))
        with self.assertRaises(ValidationError):
            validate_pdf_upload(SimpleUploadedFile("cv.docx", b"%PDF-1.4"))

    def test_link_targets(self):
        for ok in ("#projects", "/resume/", "https://example.com/x", "mailto:me@example.com", ""):
            validate_link_target(ok)
        for bad in ("javascript:alert(1)", "data:text/html,hi", "//evil.com", "ftp://x.com", "mailto:nope"):
            with self.assertRaises(ValidationError, msg=bad):
                validate_link_target(bad)


class EmbedTests(SimpleTestCase):
    def test_youtube_variants(self):
        for url in (
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10",
            "https://youtu.be/dQw4w9WgXcQ",
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
            "https://youtube.com/shorts/dQw4w9WgXcQ",
            "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
        ):
            ref = parse_video_url(url)
            self.assertEqual((ref.provider, ref.video_id), ("youtube", "dQw4w9WgXcQ"))
            self.assertEqual(ref.embed_url, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0")

    def test_vimeo_variants(self):
        self.assertEqual(parse_video_url("https://vimeo.com/76979871").embed_url,
                         "https://player.vimeo.com/video/76979871?dnt=1")
        self.assertEqual(parse_video_url("https://player.vimeo.com/video/76979871").video_id, "76979871")
        private = parse_video_url("https://vimeo.com/76979871/abc123def0")
        self.assertIn("h=abc123def0", private.embed_url)

    def test_rejects_other_hosts_and_injection(self):
        for bad in (
            "https://evil.com/watch?v=dQw4w9WgXcQ",
            '<iframe src="https://evil.com"></iframe>',
            "javascript:alert(1)",
            "https://www.youtube.com/watch?v=short",
            'https://www.youtube.com/watch?v=dQw4w9WgXcQ"onload="x',
        ):
            with self.assertRaises(ValidationError, msg=bad):
                parse_video_url(bad)


class MarkdownTests(SimpleTestCase):
    def test_formatting_kept(self):
        html = render_markdown("Hello **bold** and [link](https://example.com)\n\n- one\n- two")
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn('href="https://example.com"', html)
        self.assertIn('rel="noopener noreferrer nofollow"', html)
        self.assertIn("<li>one</li>", html)

    def test_dangerous_html_removed(self):
        html = render_markdown(
            '<script>alert(1)</script><img src=x onerror=alert(1)>[x](javascript:alert(1))'
            '<a href="#" onclick="steal()">a</a><iframe src="https://evil.com"></iframe>'
        )
        for bad in ("<script", "onerror", "javascript:", "onclick", "<iframe", "<img"):
            self.assertNotIn(bad, html)

    def test_plain_text(self):
        self.assertEqual(plain_text("**Hi** & [there](https://x.com)"), "Hi & there")


class ThemeTests(TestCase):
    def test_css_contains_saved_values(self):
        appearance = AppearanceSettings.load()
        appearance.dark_accent = "#ff8fab"
        appearance.content_width = 1000
        appearance.save()
        css = appearance.css()
        self.assertIn("--color-accent:#ff8fab", css)
        self.assertIn("--content-width:1000px", css)
        self.assertIn('[data-theme="light"]', css)

    def test_reset_to_defaults(self):
        appearance = AppearanceSettings.load()
        appearance.dark_bg = "#000000"
        appearance.font_family = "serif"
        appearance.reset_to_defaults()
        self.assertEqual(appearance.dark_bg, "#0a192f")
        self.assertEqual(appearance.font_family, "inter")

    def test_readable_contrast_helper(self):
        self.assertEqual(themes.readable_on("#64ffda"), "#0b1220")
        self.assertEqual(themes.readable_on("#0d7c66"), "#ffffff")
        self.assertGreater(themes.contrast_ratio("#ffffff", "#000000"), 20)


class MediaServiceTests(TempMediaMixin, TestCase):
    def test_image_processed_with_thumbnail(self):
        asset = create_media_asset(image_file(size=(3000, 1000)), "image")
        self.assertEqual(asset.kind, "image")
        self.assertEqual(asset.width, 2400)  # downscaled
        self.assertTrue(asset.thumbnail.name.endswith(".webp"))
        self.assertTrue(asset.file.storage.exists(asset.file.name))
        self.assertFalse(asset.is_in_use)

    def test_video_saved(self):
        asset = create_media_asset(mp4_file(), "video")
        self.assertEqual(asset.mime_type, "video/mp4")
        self.assertTrue(asset.file.name.startswith("videos/"))

    def test_replace_keeps_references_and_removes_old_file(self):
        asset = create_media_asset(image_file(color=(255, 0, 0)), "image")
        old = asset.file.name
        profile = Profile.load()
        profile.profile_image = asset
        profile.save()
        with self.captureOnCommitCallbacks(execute=True):
            replace_media_file(asset, image_file("new.jpg", fmt="JPEG"))
        asset.refresh_from_db()
        self.assertNotEqual(asset.file.name, old)
        self.assertFalse(asset.file.storage.exists(old))
        self.assertEqual(Profile.load().profile_image_id, asset.pk)

    def test_usages_and_protection(self):
        from django.db.models import ProtectedError

        asset = create_media_asset(image_file(), "image")
        profile = Profile.load()
        profile.profile_image = asset
        profile.save()
        self.assertTrue(asset.is_in_use)
        self.assertEqual(len(asset.get_usages()), 1)
        with self.assertRaises(ProtectedError):
            asset.delete()

    def test_deleting_asset_removes_files(self):
        asset = create_media_asset(image_file(), "image")
        path = asset.file.name
        with self.captureOnCommitCallbacks(execute=True):
            asset.delete()
        self.assertFalse(MediaAsset.objects.exists())
        from django.core.files.storage import default_storage

        self.assertFalse(default_storage.exists(path))


class SeoViewTests(TestCase):
    def test_robots(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        self.assertContains(response, "Disallow: /admin-panel/")
        self.assertContains(response, "Sitemap: http://testserver/sitemap.xml")

    def test_canonical_url_used(self):
        site = SiteSettings.load()
        site.canonical_url = "https://adnan.example"
        site.save()
        self.assertContains(self.client.get("/robots.txt"), "Sitemap: https://adnan.example/sitemap.xml")
        self.assertContains(self.client.get("/"), '<link rel="canonical" href="https://adnan.example/">')

    def test_sitemap_lists_only_published(self):
        from apps.portfolio.models import Project

        Project.objects.create(title="Live one", summary="x", status="published")
        Project.objects.create(title="Secret draft", summary="x", status="draft")
        response = self.client.get("/sitemap.xml")
        self.assertContains(response, "/projects/live-one/")
        self.assertNotContains(response, "secret-draft")

    def test_seo_settings_in_head(self):
        site = SiteSettings.load()
        site.site_title = "Custom Title"
        site.meta_description = "Custom description for search."
        site.meta_keywords = "ai, automation"
        site.save()
        response = self.client.get("/")
        self.assertContains(response, "<title>Custom Title</title>")
        self.assertContains(response, '<meta name="description" content="Custom description for search.">')
        self.assertContains(response, '<meta name="keywords" content="ai, automation">')
        self.assertContains(response, 'property="og:title" content="Custom Title"')


class SecurityHeaderTests(TestCase):
    def test_headers(self):
        response = self.client.get("/")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        csp = response.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("https://www.youtube-nocookie.com", csp)

    def test_styled_404(self):
        response = self.client.get("/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)

    def test_styled_csrf_failure(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("contact:submit"), {"name": "x"})
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Your session expired", status_code=403)


class WhatsAppTests(TestCase):
    def test_normalisation_to_wa_me_format(self):
        from .validators import normalize_whatsapp_number

        for raw in ("+92 300 1234567", "+92-300-123-4567", "0092 300 1234567", "92 (300) 1234567", "923001234567"):
            self.assertEqual(normalize_whatsapp_number(raw), "923001234567", raw)
        self.assertEqual(normalize_whatsapp_number("  "), "")

    def test_invalid_numbers_rejected(self):
        from .validators import normalize_whatsapp_number

        for bad in ("03001234567", "+92 300 abc", "12345", "+1234567890123456", "javascript:alert(1)"):
            with self.assertRaises(ValidationError, msg=bad):
                normalize_whatsapp_number(bad)

    def test_click_to_chat_url(self):
        profile = Profile.load()
        profile.whatsapp_number = "923001234567"
        profile.whatsapp_message = "Hi Adnan, saw your portfolio & want to talk?"
        self.assertEqual(
            profile.whatsapp_url,
            "https://wa.me/923001234567?text=Hi%20Adnan%2C%20saw%20your%20portfolio%20%26%20want%20to%20talk%3F",
        )
        self.assertEqual(profile.whatsapp_display, "+923001234567")
        self.assertTrue(profile.whatsapp_available)
        profile.whatsapp_message = ""
        self.assertEqual(profile.whatsapp_url, "https://wa.me/923001234567")
        profile.show_whatsapp = False
        self.assertFalse(profile.whatsapp_available)
        profile.whatsapp_number = ""
        self.assertEqual(profile.whatsapp_url, "")

    def test_model_validator_rejects_unnormalised(self):
        profile = Profile.load()
        profile.whatsapp_number = "+92 300 1234567"
        with self.assertRaises(ValidationError):
            profile.full_clean()


class RichTextAndInlineMediaTests(TempMediaMixin, TestCase):
    def test_headings_demoted_below_section_titles(self):
        html = render_markdown("# One\n## Two\n### Three\n#### Four\n##### Five")
        self.assertEqual(html.count("<h3>"), 3)
        self.assertEqual(html.count("<h4>"), 2)
        self.assertNotIn("<h1>", html)
        self.assertNotIn("<h2>", html)

    def test_only_local_media_images_allowed(self):
        html = render_markdown(
            "![ok](/media/projects/2026/12/a.png)\n\n![ext](https://evil.example/t.gif)\n\n"
            "![trav](/media/../db.sqlite3)\n\n![proto](//evil.example/x.png)\n\n<img src=x onerror=alert(1)>"
        )
        self.assertIn('src="/media/projects/2026/12/a.png"', html)
        for bad in ("evil.example", "db.sqlite3", "onerror", "<p></p>"):
            self.assertNotIn(bad, html)

    def test_image_in_text_counts_as_usage_and_survives_replace(self):
        from apps.portfolio.models import Project

        asset = create_media_asset(image_file("arch.png"), "image")
        project = Project.objects.create(title="P", summary="x", problem_statement=f"See ![a]({asset.url})")
        self.assertTrue(asset.is_in_use)
        self.assertIn("image in text", asset.get_usages()[0].label)
        replace_media_file(asset, image_file("arch-v2.png"))
        asset.refresh_from_db()
        project.refresh_from_db()
        self.assertIn(asset.url, project.problem_statement)
