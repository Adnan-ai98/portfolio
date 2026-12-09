"""
Safe formatted text.

Editable long-form fields accept a small Markdown subset. The Markdown is
rendered to HTML and then sanitised by nh3 with a strict allow-list, so
scripts, event handlers, iframes, styles and javascript: URLs never reach
the page. Images are allowed only from this site's own media library.
"""

import html
import re

import markdown as md
import nh3
from django.conf import settings
from django.utils.safestring import mark_safe

ALLOWED_TAGS = {
    "p", "br", "strong", "em", "b", "i", "a", "ul", "ol", "li",
    "code", "pre", "blockquote", "h3", "h4", "hr", "img",
}
ALLOWED_ATTRIBUTES = {"a": {"href", "title"}, "img": {"src", "alt", "title"}, "ol": {"start"}}
ALLOWED_URL_SCHEMES = {"http", "https", "mailto"}

MARKDOWN_HELP = (
    "Supports simple Markdown: blank line = new paragraph, **bold**, *italic*, "
    "[link text](https://…), and lists starting with “- ”. HTML is removed."
)

# Content headings sit inside sections that already have an <h2>, so
# "# Heading" / "## Heading" become <h3> and deeper levels become <h4>.
_HEADING_RE = re.compile(r"<(/?)h([1-6])>")
_IMG_WITHOUT_SRC_RE = re.compile(r"<img(?![^>]*\ssrc=)[^>]*>")
_EMPTY_P_RE = re.compile(r"<p>\s*</p>\n?")


def _demote_heading(match: re.Match) -> str:
    level = 3 if int(match.group(2)) <= 3 else 4
    return f"<{match.group(1)}h{level}>"


def is_local_media_url(url: str) -> bool:
    media_url = settings.MEDIA_URL
    return (
        bool(url)
        and url.startswith(media_url)
        and not url.startswith("//")
        and ".." not in url
        and "\\" not in url
    )


def _attribute_filter(element: str, attribute: str, value: str):
    if element == "img" and attribute == "src":
        # Only images from our own media library: keeps CSP intact and
        # prevents tracking pixels or hot-linked third-party images.
        return value if is_local_media_url(value) else None
    if element == "ol" and attribute == "start":
        return value if value.isdigit() else None
    return value


def render_markdown(text: str) -> str:
    if not text:
        return ""
    rendered = md.markdown(text, extensions=["sane_lists", "fenced_code"], output_format="html")
    rendered = _HEADING_RE.sub(_demote_heading, rendered)
    clean = nh3.clean(
        rendered,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        attribute_filter=_attribute_filter,
        url_schemes=ALLOWED_URL_SCHEMES,
        link_rel="noopener noreferrer nofollow",
        set_tag_attribute_values={"img": {"loading": "lazy", "decoding": "async"}},
    )
    clean = _EMPTY_P_RE.sub("", _IMG_WITHOUT_SRC_RE.sub("", clean))
    return mark_safe(clean)  # noqa: S308 - sanitised by nh3 above


def plain_text(text: str, limit: int | None = None) -> str:
    """Markdown -> plain text (for meta descriptions)."""
    stripped = html.unescape(nh3.clean(render_markdown(text), tags=set())).strip()
    stripped = " ".join(stripped.split())
    if limit and len(stripped) > limit:
        stripped = stripped[: limit - 1].rsplit(" ", 1)[0] + "…"
    return stripped
