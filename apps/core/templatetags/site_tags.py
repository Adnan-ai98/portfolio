import json

from django import template
from django.utils import timezone
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from apps.core.text import render_markdown

register = template.Library()

SOCIAL_ICONS = {
    "github": "github",
    "gitlab": "gitlab",
    "linkedin": "linkedin",
    "x": "twitter",
    "twitter": "twitter",
    "email": "mail",
    "website": "globe",
    "youtube": "youtube",
    "instagram": "instagram",
    "facebook": "facebook",
    "kaggle": "bar-chart-2",
    "huggingface": "cpu",
    "medium": "book-open",
    "dribbble": "dribbble",
    "codepen": "codepen",
    "other": "link",
}


@register.filter(name="markdown")
def markdown_filter(value):
    return render_markdown(value or "")


@register.simple_tag
def icon(name: str, css_class: str = "icon", label: str = ""):
    """Inline SVG from the vendored Feather sprite (MIT)."""
    href = f"{static('icons/feather-sprite.svg')}#{name}"
    if label:
        return format_html(
            '<svg class="{}" role="img" aria-label="{}" focusable="false"><use href="{}"></use></svg>',
            css_class, label, href,
        )
    return format_html(
        '<svg class="{}" aria-hidden="true" focusable="false"><use href="{}"></use></svg>',
        css_class, href,
    )


@register.filter
def social_icon(platform: str) -> str:
    return SOCIAL_ICONS.get(platform or "", "link")


def _fmt(date) -> str:
    return date.strftime("%b %Y")


@register.simple_tag
def date_range(start=None, end=None, is_current=False) -> str:
    """'Feb 2023 — Present', 'Feb 2023 — Jan 2027 (expected)', 'Mar 2025', or ''."""
    today = timezone.localdate()
    if not start and not end:
        return ""
    if is_current:
        if end and end > today:
            right = f"{_fmt(end)} (expected)"
        else:
            right = "Present"
    else:
        right = _fmt(end) if end else ""
    left = _fmt(start) if start else ""
    if left and right:
        return f"{left} — {right}" if left != right else left
    return left or right


@register.filter
def json_ld(data) -> str:
    """Serialize a dict as JSON-LD, escaped so it cannot break out of <script>."""
    payload = json.dumps(data, ensure_ascii=False)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return mark_safe(payload)  # noqa: S308 - escaped above


@register.simple_tag(takes_context=True)
def absolute_url(context, path: str) -> str:
    """Absolute URL using the configured canonical URL when available."""
    if not path:
        return ""
    if path.startswith(("http://", "https://")):
        return path
    site = context.get("site")
    base = (site.canonical_url if site else "") or ""
    if base:
        return base.rstrip("/") + "/" + path.lstrip("/")
    request = context.get("request")
    return request.build_absolute_uri(path) if request else path


@register.filter
def nav_href(section_key: str, on_home: bool) -> str:
    return f"#{section_key}" if on_home else f"/#{section_key}"


@register.filter
def in_contact(links):
    """Visible social links the owner chose to show in the contact section."""
    return [link for link in (links or []) if getattr(link, "show_in_contact", False)]


@register.filter
def display_url(url: str) -> str:
    """'https://www.linkedin.com/in/name/' -> 'linkedin.com/in/name'."""
    value = (url or "").strip()
    if value.lower().startswith("mailto:"):
        return value[7:].split("?")[0]
    for prefix in ("https://", "http://"):
        if value.lower().startswith(prefix):
            value = value[len(prefix):]
    if value.lower().startswith("www."):
        value = value[4:]
    return value.rstrip("/")
