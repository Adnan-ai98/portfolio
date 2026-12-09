"""
YouTube / Vimeo URL parsing.

Only video IDs are extracted from what the admin pastes; embed URLs are then
built server-side from those IDs. Arbitrary iframe HTML is never accepted.
"""

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from django.core.exceptions import ValidationError

YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
VIMEO_HOSTS = {"vimeo.com", "www.vimeo.com", "player.vimeo.com"}

YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
VIMEO_ID_RE = re.compile(r"^\d{1,12}$")
VIMEO_HASH_RE = re.compile(r"^[0-9a-f]{6,20}$")

ERROR = "Enter a valid YouTube or Vimeo video URL (for example https://www.youtube.com/watch?v=…)."


@dataclass(frozen=True)
class VideoRef:
    provider: str  # "youtube" | "vimeo"
    video_id: str
    private_hash: str = ""

    @property
    def embed_url(self) -> str:
        return build_embed_url(self.provider, self.video_id, self.private_hash)

    @property
    def canonical_url(self) -> str:
        if self.provider == "youtube":
            return f"https://www.youtube.com/watch?v={self.video_id}"
        suffix = f"/{self.private_hash}" if self.private_hash else ""
        return f"https://vimeo.com/{self.video_id}{suffix}"


def parse_video_url(url: str) -> VideoRef:
    url = (url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValidationError(ERROR, code="invalid_video_url")
    host = parsed.hostname.lower()
    segments = [s for s in parsed.path.split("/") if s]

    if host in YOUTUBE_HOSTS or host == "youtu.be":
        video_id = None
        if host == "youtu.be":
            video_id = segments[0] if segments else None
        elif parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [None])[0]
        elif len(segments) >= 2 and segments[0] in {"embed", "shorts", "live", "v"}:
            video_id = segments[1]
        if video_id and YOUTUBE_ID_RE.match(video_id):
            return VideoRef("youtube", video_id)
        raise ValidationError(ERROR, code="invalid_video_url")

    if host in VIMEO_HOSTS:
        query_hash = parse_qs(parsed.query).get("h", [""])[0]
        ids = [s for s in segments if VIMEO_ID_RE.match(s)]
        if not ids:
            raise ValidationError(ERROR, code="invalid_video_url")
        video_id = ids[-1]
        private_hash = query_hash
        idx = segments.index(video_id)
        if not private_hash and idx + 1 < len(segments) and VIMEO_HASH_RE.match(segments[idx + 1]):
            private_hash = segments[idx + 1]
        if private_hash and not VIMEO_HASH_RE.match(private_hash):
            private_hash = ""
        return VideoRef("vimeo", video_id, private_hash)

    raise ValidationError(
        "Only YouTube and Vimeo links are supported for external videos.",
        code="unsupported_video_host",
    )


def build_embed_url(provider: str, video_id: str, private_hash: str = "") -> str:
    if provider == "youtube" and YOUTUBE_ID_RE.match(video_id or ""):
        # Privacy-enhanced mode: no cookies until the visitor plays the video.
        return f"https://www.youtube-nocookie.com/embed/{video_id}?rel=0"
    if provider == "vimeo" and VIMEO_ID_RE.match(video_id or ""):
        url = f"https://player.vimeo.com/video/{video_id}?dnt=1"
        if private_hash and VIMEO_HASH_RE.match(private_hash):
            url += f"&h={private_hash}"
        return url
    return ""
