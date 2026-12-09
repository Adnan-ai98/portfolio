from django.utils.functional import SimpleLazyObject

from .site import get_site_bundle


def site(request):
    """Site-wide singletons for every template (profile, settings, appearance)."""

    def social_links():
        from apps.portfolio.selectors import visible_social_links

        return visible_social_links()

    bundle = get_site_bundle(request)
    return {
        "profile": bundle.profile,
        "site": bundle.settings,
        "appearance": bundle.appearance,
        "social_links": SimpleLazyObject(social_links),
    }
