"""Per-request access to the site-wide singletons (one query each, cached on the request)."""

from .models import AppearanceSettings, Profile, Section, SiteSettings


class SiteBundle:
    def __init__(self):
        self.profile = Profile.load()
        self.settings = SiteSettings.load()
        self.appearance = AppearanceSettings.load()


def get_site_bundle(request=None) -> SiteBundle:
    if request is not None:
        bundle = getattr(request, "_site_bundle", None)
        if bundle is None:
            bundle = SiteBundle()
            request._site_bundle = bundle
        return bundle
    return SiteBundle()


def get_sections() -> list[Section]:
    sections = list(Section.objects.all())
    if len(sections) < len(Section.DEFAULTS):
        Section.ensure_defaults()
        sections = list(Section.objects.all())
    return sections
