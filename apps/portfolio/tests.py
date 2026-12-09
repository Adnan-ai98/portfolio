from datetime import date

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from apps.core.media import create_media_asset
from apps.core.models import MediaAsset, Profile, Section, SiteSettings
from apps.core.testing import TempMediaMixin, image_file, mp4_file

from .models import (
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
from .sample_content import load_sample_content, remove_sample_content, sample_counts
from .services import move_item


class TechnologyTests(TestCase):
    def test_from_text_dedupes_and_reuses_case_insensitively(self):
        Technology.objects.create(name="Python", slug="python")
        techs = Technology.from_text("python, LangChain ,  langchain, n8n,, ")
        self.assertEqual([t.name for t in techs], ["Python", "LangChain", "n8n"])
        self.assertEqual(Technology.objects.count(), 3)

    def test_case_insensitive_unique(self):
        Technology.objects.create(name="Django", slug="django")
        with self.assertRaises(IntegrityError):
            Technology.objects.create(name="django", slug="django-2")


class ProjectModelTests(TempMediaMixin, TestCase):
    def test_slug_generated_and_unique(self):
        a = Project.objects.create(title="RAG Assistant", summary="x")
        b = Project.objects.create(title="RAG Assistant", summary="y")
        self.assertEqual(a.slug, "rag-assistant")
        self.assertEqual(b.slug, "rag-assistant-2")

    def test_published_at_set_once(self):
        project = Project.objects.create(title="P", summary="x", status="published")
        self.assertIsNotNone(project.published_at)

    def test_external_video_normalised(self):
        project = Project(title="V", summary="x", video_type="external", video_url="https://youtu.be/dQw4w9WgXcQ")
        project.full_clean()
        project.save()
        self.assertEqual(project.video_url, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(project.video_embed_url, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0")
        self.assertTrue(project.has_video)

    def test_external_video_invalid(self):
        project = Project(title="V", summary="x", video_type="external", video_url="https://evil.com/v")
        with self.assertRaises(ValidationError):
            project.full_clean()

    def test_local_video_requires_file(self):
        project = Project(title="V", summary="x", video_type="local")
        with self.assertRaises(ValidationError):
            project.full_clean()
        project.video = create_media_asset(mp4_file(), "video")
        project.full_clean()

    def test_switching_video_type_clears_other_data(self):
        video = create_media_asset(mp4_file(), "video")
        project = Project.objects.create(title="V", summary="x", video_type="local", video=video)
        project.video_type = "none"
        project.save()
        self.assertIsNone(project.video)
        self.assertFalse(video.is_in_use)


class DateValidationTests(TestCase):
    def test_end_before_start_rejected(self):
        exp = Experience(company="A", role="B", start_date=date(2025, 5, 1), end_date=date(2025, 1, 1))
        with self.assertRaises(ValidationError):
            exp.full_clean()

    def test_current_role_cannot_have_end_date(self):
        exp = Experience(company="A", role="B", start_date=date(2025, 1, 1), end_date=date(2025, 5, 1), is_current=True)
        with self.assertRaises(ValidationError):
            exp.full_clean()

    def test_education_in_progress_may_have_expected_end(self):
        edu = Education(institution="IUB", degree="BS", start_date=date(2023, 2, 1),
                        end_date=date(2027, 1, 31), is_current=True)
        edu.full_clean()

    def test_db_constraint(self):
        with self.assertRaises(IntegrityError):
            Experience.objects.create(company="A", role="B", start_date=date(2025, 5, 1), end_date=date(2024, 1, 1))


class OrderingTests(TestCase):
    def test_move_item_within_scope(self):
        cat = SkillCategory.objects.create(name="Cat")
        other = SkillCategory.objects.create(name="Other")
        Skill.objects.create(category=cat, name="A", order=0)
        b = Skill.objects.create(category=cat, name="B", order=0)  # duplicate order values
        Skill.objects.create(category=other, name="Z", order=0)
        self.assertTrue(move_item(b, "up", Skill.objects.filter(category=cat)))
        names = list(Skill.objects.filter(category=cat).order_by("order").values_list("name", flat=True))
        self.assertEqual(names, ["B", "A"])
        self.assertFalse(move_item(Skill.objects.get(name="B"), "up", Skill.objects.filter(category=cat)))


class PublicSiteTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cat = SkillCategory.objects.create(name="Generative AI")
        Skill.objects.create(category=cls.cat, name="LangChain")
        Skill.objects.create(category=cls.cat, name="Hidden Skill", is_visible=False)
        Experience.objects.create(company="Acme AI", role="ML Intern", is_published=True)
        Experience.objects.create(company="Secret Co", role="Hidden Role", is_published=False)
        Education.objects.create(institution="IUB", degree="BS", field_of_study="Artificial Intelligence")
        Certification.objects.create(title="Visible Cert", issuer="Org")
        SocialLink.objects.create(platform="github", url="https://github.com/example")
        SocialLink.objects.create(platform="x", url="https://x.com/hidden", is_visible=False)
        cls.published = Project.objects.create(title="Published Project", summary="Shown publicly", status="published", is_featured=True)
        cls.draft = Project.objects.create(title="Draft Project", summary="Not public", status="draft")

    def test_home_renders_all_sections_from_database(self):
        response = self.client.get(reverse("portfolio:home"))
        self.assertEqual(response.status_code, 200)
        for text in ("Muhammad Adnan", "ML Intern", "Acme AI", "LangChain", "Published Project",
                     "Artificial Intelligence", "Visible Cert", "https://github.com/example"):
            self.assertContains(response, text)
        for key in ("about", "experience", "skills", "projects", "education", "certifications", "contact"):
            self.assertContains(response, f'id="{key}"')

    def test_hidden_and_draft_content_not_shown(self):
        response = self.client.get(reverse("portfolio:home"))
        for text in ("Hidden Role", "Secret Co", "Hidden Skill", "Draft Project", "x.com/hidden"):
            self.assertNotContains(response, text)

    def test_disabled_section_removed_with_nav_link(self):
        Section.objects.filter(key="skills").update(is_enabled=False)
        response = self.client.get(reverse("portfolio:home"))
        self.assertNotContains(response, 'id="skills"')
        self.assertNotContains(response, 'data-nav-link="skills"')
        self.assertContains(response, 'data-nav-link="projects"')

    def test_empty_section_skipped(self):
        Certification.objects.all().delete()
        response = self.client.get(reverse("portfolio:home"))
        self.assertNotContains(response, 'id="certifications"')

    def test_section_order_and_headings(self):
        Section.objects.filter(key="contact").update(order=1, heading="Say hello")
        Section.objects.filter(key="about").update(order=20)
        html = self.client.get(reverse("portfolio:home")).content.decode()
        self.assertIn("Say hello", html)
        self.assertLess(html.index('id="contact"'), html.index('id="about"'))

    def test_profile_changes_appear(self):
        profile = Profile.load()
        profile.headline = "A brand new headline"
        profile.show_availability = False
        profile.save()
        response = self.client.get(reverse("portfolio:home"))
        self.assertContains(response, "A brand new headline")
        self.assertNotContains(response, "availability__dot")

    def test_published_project_detail(self):
        response = self.client.get(self.published.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<title>Published Project — Muhammad Adnan</title>", html=False)
        self.assertContains(response, 'content="Shown publicly"')

    def test_draft_project_returns_404(self):
        self.assertEqual(self.client.get(reverse("portfolio:project_detail", args=[self.draft.slug])).status_code, 404)

    def test_project_detail_media(self):
        project = self.published
        for i in range(2):
            ProjectImage.objects.create(project=project, asset=create_media_asset(image_file(), "image"),
                                        caption=f"Caption {i}", alt_text=f"Alt {i}", order=i)
        project.video_type = "external"
        project.video_url = "https://vimeo.com/76979871"
        project.full_clean()
        project.save()
        response = self.client.get(project.get_absolute_url())
        self.assertContains(response, "Caption 0")
        self.assertContains(response, 'alt="Alt 1"')
        self.assertContains(response, 'src="https://player.vimeo.com/video/76979871?dnt=1"')
        self.assertContains(response, "data-lightbox")

    def test_local_video_rendered(self):
        project = self.published
        project.video_type = "local"
        project.video = create_media_asset(mp4_file(), "video")
        project.save()
        response = self.client.get(project.get_absolute_url())
        self.assertContains(response, '<source src="/media/videos/')
        self.assertContains(response, 'type="video/mp4"')

    def test_related_projects(self):
        tech = Technology.objects.create(name="Python", slug="python")
        other = Project.objects.create(title="Related One", summary="x", status="published")
        other.technologies.add(tech)
        self.published.technologies.add(tech)
        self.draft.technologies.add(tech)
        response = self.client.get(self.published.get_absolute_url())
        self.assertContains(response, "Related One")
        self.assertNotContains(response, "Draft Project")

    def test_markdown_rendered_safely(self):
        profile = Profile.load()
        profile.about = "I like **bold**. <script>alert('x')</script>"
        profile.save()
        response = self.client.get(reverse("portfolio:home"))
        self.assertContains(response, "<strong>bold</strong>")
        self.assertNotContains(response, "<script>alert")

    def test_resume_button_only_when_available(self):
        self.assertNotContains(self.client.get("/"), 'href="/resume/"')
        self.assertEqual(self.client.get("/resume/").status_code, 404)

    def test_theme_variables_and_toggle(self):
        response = self.client.get("/")
        self.assertContains(response, '<style id="theme-vars">')
        self.assertContains(response, 'data-allow-toggle="on"')
        self.assertContains(response, "data-theme-toggle")

    def test_sample_badges_toggle(self):
        Project.objects.filter(pk=self.published.pk).update(is_sample=True)
        self.assertContains(self.client.get("/"), "pill--sample")
        site = SiteSettings.load()
        site.show_sample_badges = False
        site.save()
        self.assertNotContains(self.client.get("/"), "pill--sample")


class SampleContentTests(TempMediaMixin, TestCase):
    def test_load_is_idempotent_and_remove_keeps_owner_content(self):
        load_sample_content()
        counts = sample_counts()
        self.assertEqual(counts["projects"], 6)
        load_sample_content()
        self.assertEqual(sample_counts(), counts)
        self.assertEqual(Project.objects.published().count(), 6)

        edited = Project.objects.get(slug="structured-llm-json-extractor")
        edited.is_sample = False
        edited.save()
        own = Project.objects.create(title="My own project", summary="x")

        remove_sample_content()
        self.assertEqual(sample_counts()["projects"], 0)
        self.assertTrue(Project.objects.filter(pk=own.pk).exists())
        self.assertTrue(Project.objects.filter(pk=edited.pk).exists())
        # Real facts stay: education, social links and confirmed skills.
        self.assertTrue(Education.objects.exists())
        self.assertTrue(SocialLink.objects.filter(platform="github").exists())
        self.assertTrue(Skill.objects.filter(name="LangChain").exists())
        self.assertFalse(Skill.objects.filter(name="Pydantic").exists())
        # Cover of the kept project survives; other sample media is gone.
        self.assertTrue(MediaAsset.objects.filter(pk=edited.cover_id).exists())
        self.assertEqual(MediaAsset.objects.count(), 1)

    def test_management_command(self):
        from django.core.management import call_command
        from io import StringIO

        out = StringIO()
        call_command("load_sample_content", stdout=out)
        self.assertIn("Sample content loaded", out.getvalue())
        call_command("load_sample_content", "--remove", stdout=out)
        self.assertEqual(Project.objects.count(), 0)


class NavigationAndContactTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        SocialLink.objects.create(platform="github", url="https://github.com/Adnan-ai98", order=0)
        SocialLink.objects.create(platform="linkedin", url="https://www.linkedin.com/in/muhammad-adnan-597924404/", order=1)
        Project.objects.create(title="Live", summary="x", status="published")
        profile = Profile.load()
        profile.email = "adnan@example.com"
        profile.whatsapp_number = "923001234567"
        profile.whatsapp_message = "Hello Adnan"
        profile.save()

    def home(self):
        return self.client.get("/").content.decode()

    def contact_html(self, html):
        start = html.index('id="contact"')
        return html[start:html.index("</section>", start)]

    def upload_resume(self):
        from django.core.files.base import ContentFile

        site = SiteSettings.load()
        site.resume.save("cv.pdf", ContentFile(b"%PDF-1.4 test"), save=False)
        site.save()

    def test_top_navigation_replaces_sidebar(self):
        html = self.home()
        self.assertNotIn('class="sidebar"', html)
        self.assertIn('class="site-header"', html)
        self.assertIn('aria-controls="site-nav"', html)
        nav = html[html.index('id="site-nav"'):html.index("</nav>", html.index('id="site-nav"'))]
        labels = [s.nav_label for s in Section.objects.exclude(key="hero").order_by("order")]
        positions = [nav.index(f">{label}</a>") for label in labels if f'data-nav-link="{Section.objects.get(nav_label=label).key}"' in nav]
        self.assertEqual(positions, sorted(positions))  # dashboard order respected
        self.assertIn('href="#projects"', nav)
        self.assertIn('class="no-js nav-minimal"', html)

    def test_detail_page_nav_links_point_home(self):
        html = self.client.get("/projects/live/").content.decode()
        self.assertIn('href="/#projects"', html)

    def test_resume_button_only_in_navigation(self):
        self.assertNotIn('href="/resume/"', self.home())  # no resume -> no button anywhere
        self.upload_resume()
        html = self.home()
        self.assertEqual(html.count('href="/resume/"'), 1)
        nav_start = html.index('id="site-nav"')
        self.assertLess(nav_start, html.index('href="/resume/"'), "resume link must be inside the nav")
        self.assertLess(html.index('href="/resume/"'), html.index("</nav>", nav_start))
        self.assertNotIn("/resume/", self.contact_html(html))
        self.assertEqual(self.client.get("/projects/live/").content.decode().count('href="/resume/"'), 1)

    def test_contact_methods(self):
        contact = self.contact_html(self.home())
        self.assertIn('href="mailto:adnan@example.com"', contact)
        self.assertIn('href="https://wa.me/923001234567?text=Hello%20Adnan"', contact)
        self.assertIn('target="_blank" rel="noopener noreferrer"', contact)
        self.assertIn('data-contact-social="github"', contact)
        self.assertIn('data-contact-social="linkedin"', contact)
        self.assertIn("linkedin.com/in/muhammad-adnan-597924404", contact)
        self.assertIn("Bahawalpur, Pakistan", contact)
        self.assertIn('id="contact-form"', contact)

    def test_whatsapp_shows_button_only_not_the_number(self):
        contact = self.contact_html(self.home())
        self.assertEqual(contact.count("wa.me/"), 1)  # the button, not a second row
        self.assertIn("data-whatsapp-link", contact)
        self.assertNotIn("+923001234567", contact)
        self.assertNotIn("contact-method__label\">WhatsApp", contact)

    def test_whatsapp_hidden_when_unconfigured_or_switched_off(self):
        Profile.objects.filter(pk=1).update(show_whatsapp=False)
        self.assertNotIn("wa.me", self.home())
        Profile.objects.filter(pk=1).update(show_whatsapp=True, whatsapp_number="")
        self.assertNotIn("wa.me", self.home())

    def test_email_and_social_contact_toggles(self):
        Profile.objects.filter(pk=1).update(show_email=False)
        SocialLink.objects.filter(platform="linkedin").update(show_in_contact=False)
        contact = self.contact_html(self.home())
        self.assertNotIn("mailto:adnan@example.com", contact)
        self.assertNotIn('data-contact-social="linkedin"', contact)
        self.assertIn('data-contact-social="github"', contact)
        SocialLink.objects.filter(platform="github").update(is_visible=False)
        self.assertNotIn('data-contact-social="github"', self.contact_html(self.home()))


class ExperienceDescriptionTests(TestCase):
    def test_description_is_collapsible_and_keeps_links_and_lists(self):
        from .models import Experience

        Experience.objects.create(
            company="Acme", role="Dev",
            description="Intro text.\n\n- one\n- two\n\nSee the [write-up](https://example.com/paper).",
        )
        html = self.client.get("/").content.decode()
        start = html.index('id="experience"')
        section = html[start:html.index("</section>", start)]
        self.assertIn('<div class="prose prose--sm" data-collapsible>', section)
        self.assertIn("<li>one</li>", section)
        self.assertIn('href="https://example.com/paper"', section)  # link stays in the markup


class ProjectSectionsTests(TempMediaMixin, TestCase):
    def make_project(self, **fields):
        data = {"title": "Vision Pipeline", "summary": "Detects defects on a production line.",
                "category": "Computer Vision", "status": "published"}
        data.update(fields)
        project = Project.objects.create(**data)
        project.technologies.set(Technology.from_text("Python, OpenCV"))
        return project

    def detail(self, project):
        response = self.client.get(project.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_header_shows_core_details(self):
        project = self.make_project(
            github_url="https://github.com/example/vision", live_url="https://vision.example.com",
            cover=create_media_asset(image_file("cover.png"), "image", alt_text="Pipeline dashboard"),
        )
        html = self.detail(project)
        header = html[html.index('class="project-header"'):html.index("</header>", html.index('class="project-header"'))]
        for text in ("Vision Pipeline", "Computer Vision", "Detects defects on a production line.", "Python", "OpenCV",
                     'href="https://github.com/example/vision"', 'href="https://vision.example.com"'):
            self.assertIn(text, header)
        self.assertIn('class="project-cover"', html)
        self.assertIn('alt="Pipeline dashboard"', html)

    def test_links_hidden_when_not_set(self):
        html = self.detail(self.make_project())
        self.assertNotIn("Source code", html)
        self.assertNotIn("Live demo", html)

    def test_three_sections_with_navigation_in_order(self):
        project = self.make_project(
            overview="Overview text with **bold** and *italic*.",
            problem_statement="## Before\n\n- Manual checks\n- Missed defects",
            proposed_solution="1. Capture images\n2. Classify defects\n\n### Result\n\nFaster checks.",
        )
        html = self.detail(project)
        nav = html[html.index("data-section-tabs"):html.index("</nav>", html.index("data-section-tabs"))]
        positions = [nav.index(f'href="#{anchor}"') for anchor in ("overview", "problem-statement", "proposed-solution")]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(nav.count("data-section-tab="), 3)
        for number, title in (("01", "Overview"), ("02", "Problem Statement"), ("03", "Proposed Solution")):
            self.assertIn(f'<span class="case-section__num">{number}.</span> {title}', html)
        self.assertLess(html.index('id="overview"'), html.index('id="problem-statement"'))
        self.assertLess(html.index('id="problem-statement"'), html.index('id="proposed-solution"'))
        self.assertLess(html.index("data-section-tabs"), html.index('id="overview"'))
        # Rich formatting rendered safely
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("<em>italic</em>", html)
        self.assertIn("<h3>Before</h3>", html)
        self.assertIn("<li>Missed defects</li>", html)
        self.assertIn("<ol>", html)

    def test_empty_sections_and_links_hidden(self):
        project = self.make_project(overview="Only an overview.", problem_statement="   \n ", proposed_solution="")
        html = self.detail(project)
        self.assertIn('href="#overview"', html)
        self.assertNotIn('href="#problem-statement"', html)
        self.assertNotIn('id="problem-statement"', html)
        self.assertNotIn('href="#proposed-solution"', html)
        self.assertNotIn('id="proposed-solution"', html)

    def test_only_later_section_present(self):
        html = self.detail(self.make_project(proposed_solution="Just the solution."))
        self.assertNotIn('href="#overview"', html)
        self.assertIn('href="#proposed-solution"', html)
        self.assertIn("03.</span> Proposed Solution", html)

    def test_no_sections_means_no_section_navigation(self):
        html = self.detail(self.make_project())
        self.assertNotIn("data-section-tabs", html)
        self.assertNotIn("case-study", html)

    def test_no_other_description_sections(self):
        html = self.detail(self.make_project(overview="A", problem_statement="B", proposed_solution="C"))
        self.assertEqual(html.count('class="case-section"'), 3)
        self.assertNotIn('aria-label="Project description"', html)

    def test_project_cards_still_use_summary(self):
        self.make_project(overview="LONG OVERVIEW TEXT NOT ON CARDS", is_featured=False)
        home = self.client.get("/").content.decode()
        self.assertIn("Detects defects on a production line.", home)
        self.assertNotIn("LONG OVERVIEW TEXT NOT ON CARDS", home)

    def test_detail_sections_property(self):
        project = Project(title="P", summary="x", overview="o", proposed_solution="s")
        self.assertEqual([s["anchor"] for s in project.detail_sections], ["overview", "proposed-solution"])

    def test_inline_media_image_rendered_external_blocked(self):
        asset = create_media_asset(image_file("diagram.png"), "image")
        project = self.make_project(overview=f"![Architecture]({asset.url})\n\n![x](https://tracker.example/p.gif)")
        html = self.detail(project)
        self.assertIn(f'src="{asset.url}"', html)
        self.assertIn('alt="Architecture"', html)
        self.assertIn('loading="lazy"', html)
        self.assertNotIn("tracker.example", html)

    def test_sample_project_has_all_three_sections(self):
        load_sample_content()
        project = Project.objects.get(slug="document-intelligence-rag")
        self.assertEqual(len(project.detail_sections), 3)


class DescriptionMigrationTests(TransactionTestCase):
    """The old single description must become the Overview, not be lost."""

    def test_existing_description_becomes_overview(self):
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor

        executor = MigrationExecutor(connection)
        before = [("portfolio", "0002_sociallink_show_in_contact")]
        after = [("portfolio", "0003_project_description_sections")]
        executor.migrate(before)
        old_apps = executor.loader.project_state(before).apps
        OldProject = old_apps.get_model("portfolio", "Project")
        OldProject.objects.create(title="Legacy", slug="legacy", summary="s", description="Kept **text**")
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(after)
        new_apps = executor.loader.project_state(after).apps
        project = new_apps.get_model("portfolio", "Project").objects.get(slug="legacy")
        self.assertEqual(project.overview, "Kept **text**")
        self.assertEqual(project.problem_statement, "")
        self.assertEqual(project.proposed_solution, "")
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())


class SectionLabelTests(TestCase):
    def test_no_terminal_style_labels_but_headings_kept(self):
        SkillCategory.objects.create(name="AI").skills.create(name="LangChain")
        Experience.objects.create(company="Acme", role="Intern")
        Education.objects.create(institution="IUB", degree="BS")
        Certification.objects.create(title="Cert")
        Project.objects.create(title="P", summary="x", status="published")
        html = self.client.get("/").content.decode()
        self.assertNotIn("~/", html)
        for heading in ("About me", "Experience", "Skills &amp; technologies", "Selected projects",
                        "Education", "Certifications &amp; achievements", "Get in touch"):
            self.assertIn(f">{heading}</h2>", html)
