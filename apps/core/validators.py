"""
Server-side validators for uploads, colours and links.

Uploads are checked by extension, size AND content (magic bytes / Pillow
decoding). Front-end `accept=` attributes are only a convenience.
"""

import re
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.utils.deconstruct import deconstructible
from PIL import Image, UnidentifiedImageError

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
VIDEO_EXTENSIONS = {".mp4"}
MAX_IMAGE_PIXELS = 40_000_000  # ~40 megapixels; blocks decompression bombs

IMAGE_ACCEPT = ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
VIDEO_ACCEPT = ".mp4,video/mp4"
PDF_ACCEPT = ".pdf,application/pdf"

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

http_url_validator = URLValidator(schemes=["http", "https"])


def _extension(file) -> str:
    return Path(getattr(file, "name", "") or "").suffix.lower()


def _check_size(file, max_mb: int, label: str) -> None:
    if file.size > max_mb * 1024 * 1024:
        raise ValidationError(
            f"This {label} is {file.size / (1024 * 1024):.1f} MB. The maximum allowed size is {max_mb} MB.",
            code="file_too_large",
        )


def _read_head(file, length: int) -> bytes:
    file.seek(0)
    head = file.read(length)
    file.seek(0)
    return head


def validate_image_upload(file) -> None:
    ext = _extension(file)
    if ext not in IMAGE_EXTENSIONS:
        raise ValidationError("Upload a JPG, JPEG, PNG or WEBP image.", code="invalid_extension")
    _check_size(file, settings.MAX_IMAGE_UPLOAD_MB, "image")

    try:
        file.seek(0)
        with Image.open(file) as img:
            detected = img.format
            width, height = img.size
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValidationError(
            "This file is not a valid image or is corrupted.", code="invalid_image"
        ) from None
    finally:
        file.seek(0)

    if detected != IMAGE_FORMATS[ext]:
        raise ValidationError(
            "The file extension does not match the image content.", code="extension_mismatch"
        )
    if width * height > MAX_IMAGE_PIXELS:
        raise ValidationError(
            "This image's dimensions are too large (maximum about 40 megapixels).",
            code="image_too_large",
        )


def validate_video_upload(file) -> None:
    if _extension(file) not in VIDEO_EXTENSIONS:
        raise ValidationError("Upload an MP4 video.", code="invalid_extension")
    _check_size(file, settings.MAX_VIDEO_UPLOAD_MB, "video")
    head = _read_head(file, 12)
    # ISO base media files (MP4) carry an 'ftyp' box at byte offset 4.
    if len(head) < 12 or head[4:8] != b"ftyp":
        raise ValidationError("This file is not a valid MP4 video.", code="invalid_video")


def validate_pdf_upload(file) -> None:
    if _extension(file) != ".pdf":
        raise ValidationError("Upload a PDF file.", code="invalid_extension")
    _check_size(file, settings.MAX_RESUME_UPLOAD_MB, "PDF")
    if _read_head(file, 5) != b"%PDF-":
        raise ValidationError("This file is not a valid PDF.", code="invalid_pdf")


def validate_hex_color(value: str) -> None:
    if not HEX_COLOR_RE.match(value or ""):
        raise ValidationError("Enter a colour in #RRGGBB format, e.g. #64FFDA.", code="invalid_color")


@deconstructible
class LinkTargetValidator:
    """
    Allows an in-page anchor (#projects), a site path (/resume/), mailto:
    links, or an absolute http(s) URL. Rejects javascript:, data:, etc.
    """

    message = "Enter #section, /path, mailto:address or a full http(s):// URL."

    def __call__(self, value: str) -> None:
        value = (value or "").strip()
        if not value:
            return
        if re.fullmatch(r"#[A-Za-z][A-Za-z0-9_-]{0,60}", value):
            return
        if re.fullmatch(r"/[A-Za-z0-9/_\-.~%#?=&]*", value) and not value.startswith("//"):
            return
        if value.lower().startswith("mailto:"):
            from django.core.validators import validate_email

            try:
                validate_email(value[7:].split("?")[0])
                return
            except ValidationError:
                raise ValidationError(self.message, code="invalid_link") from None
        try:
            http_url_validator(value)
        except ValidationError:
            raise ValidationError(self.message, code="invalid_link") from None

    def __eq__(self, other):
        return isinstance(other, LinkTargetValidator)


validate_link_target = LinkTargetValidator()


@deconstructible
class SocialUrlValidator:
    """http(s) URLs, or mailto: for email links."""

    def __call__(self, value: str) -> None:
        value = (value or "").strip()
        if value.lower().startswith("mailto:"):
            from django.core.validators import validate_email

            validate_email(value[7:].split("?")[0])
            return
        http_url_validator(value)

    def __eq__(self, other):
        return isinstance(other, SocialUrlValidator)


validate_social_url = SocialUrlValidator()


WHATSAPP_DIGITS_RE = re.compile(r"^[1-9]\d{7,14}$")
WHATSAPP_FORMAT_HELP = "Use international format with the country code, e.g. +92 300 1234567."


def normalize_whatsapp_number(value: str) -> str:
    """
    '+92 300-123 4567' / '0092 300 1234567' -> '923001234567' (wa.me format:
    country code + number, digits only, no '+', no leading zeros).
    """
    raw = (value or "").strip()
    if not raw:
        return ""
    digits = re.sub(r"[\s\-().]", "", raw)
    if digits.startswith("+"):
        digits = digits[1:]
    elif digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        raise ValidationError(
            "This looks like a local number. " + WHATSAPP_FORMAT_HELP, code="local_number"
        )
    if not WHATSAPP_DIGITS_RE.match(digits):
        raise ValidationError("Enter a valid phone number. " + WHATSAPP_FORMAT_HELP, code="invalid_phone")
    return digits


def validate_whatsapp_digits(value: str) -> None:
    if value and not WHATSAPP_DIGITS_RE.match(value):
        raise ValidationError("Enter a valid phone number. " + WHATSAPP_FORMAT_HELP, code="invalid_phone")
