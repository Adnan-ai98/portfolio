"""
Media library services: creating, replacing and deleting uploaded files.

Images are re-encoded on upload: orientation is fixed, EXIF metadata (which
can contain GPS location) is stripped, very large images are downscaled and
a small WEBP thumbnail is generated for cards and lists.
"""

import logging
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps

from .models import MediaAsset

logger = logging.getLogger(__name__)

MAX_DIMENSION = 2400
THUMB_DIMENSION = 800
FORMAT_INFO = {
    "JPEG": (".jpg", "image/jpeg"),
    "PNG": (".png", "image/png"),
    "WEBP": (".webp", "image/webp"),
}


class ProcessedImage:
    def __init__(self, content: bytes, thumb: bytes, ext: str, mime: str, width: int, height: int):
        self.content, self.thumb = content, thumb
        self.ext, self.mime, self.width, self.height = ext, mime, width, height


def process_image(uploaded) -> ProcessedImage:
    uploaded.seek(0)
    with Image.open(uploaded) as source:
        fmt = source.format
        img = ImageOps.exif_transpose(source)
        img.load()
    if fmt not in FORMAT_INFO:
        raise ValueError(f"Unsupported image format: {fmt}")

    if img.mode in ("P", "PA", "LA"):
        img = img.convert("RGBA")
    elif img.mode in ("CMYK", "I", "F", "I;16"):
        img = img.convert("RGB")
    if fmt == "JPEG" and img.mode != "RGB":
        img = img.convert("RGB")

    if max(img.size) > MAX_DIMENSION:
        img.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.Resampling.LANCZOS)

    buffer = BytesIO()
    if fmt == "JPEG":
        img.save(buffer, "JPEG", quality=85, optimize=True, progressive=True)
    elif fmt == "PNG":
        img.save(buffer, "PNG", optimize=True)
    else:
        img.save(buffer, "WEBP", quality=85, method=4)

    thumb_img = img.copy()
    thumb_img.thumbnail((THUMB_DIMENSION, THUMB_DIMENSION), Image.Resampling.LANCZOS)
    thumb_buffer = BytesIO()
    thumb_img.save(thumb_buffer, "WEBP", quality=80, method=4)

    ext, mime = FORMAT_INFO[fmt]
    width, height = img.size
    return ProcessedImage(buffer.getvalue(), thumb_buffer.getvalue(), ext, mime, width, height)


def _apply_file(asset: MediaAsset, uploaded, kind: str) -> list[str]:
    """Write new file(s) to the asset. Returns old storage paths to delete later."""
    old_paths = [p for p in (asset.file.name, asset.thumbnail.name) if p]
    original = Path(uploaded.name).name[:255]

    if kind == MediaAsset.Kind.IMAGE:
        processed = process_image(uploaded)
        asset.file.save(f"upload{processed.ext}", ContentFile(processed.content), save=False)
        asset.thumbnail.save("thumb.webp", ContentFile(processed.thumb), save=False)
        asset.mime_type = processed.mime
        asset.width, asset.height = processed.width, processed.height
        asset.size = len(processed.content)
    else:
        uploaded.seek(0)
        asset.file.save("upload.mp4", uploaded, save=False)
        asset.thumbnail = ""
        asset.mime_type = "video/mp4"
        asset.width = asset.height = None
        asset.size = asset.file.size

    asset.kind = kind
    asset.original_name = original
    return old_paths


def default_folder(kind: str) -> str:
    return MediaAsset.Folder.VIDEOS if kind == MediaAsset.Kind.VIDEO else MediaAsset.Folder.PROJECTS


def create_media_asset(uploaded, kind: str, folder: str | None = None, *, title: str = "",
                       alt_text: str = "", is_sample: bool = False) -> MediaAsset:
    """Create a library item from an already-validated upload."""
    asset = MediaAsset(
        kind=kind,
        folder=folder or default_folder(kind),
        title=title[:200],
        alt_text=alt_text[:300],
        is_sample=is_sample,
    )
    _apply_file(asset, uploaded, kind)
    try:
        asset.save()
    except Exception:
        _delete_paths([p for p in (asset.file.name, asset.thumbnail.name) if p])
        raise
    return asset


def replace_media_file(asset: MediaAsset, uploaded) -> MediaAsset:
    """Swap the file behind an asset. Everything referencing it updates automatically."""
    old_name = asset.file.name
    old_paths = _apply_file(asset, uploaded, asset.kind)
    asset.save()
    rewrite_text_references(old_name, asset.file.name)
    transaction.on_commit(lambda: _delete_paths(old_paths))
    return asset


def rewrite_text_references(old_name: str, new_name: str) -> int:
    """Point Markdown images that embedded the old file at the replacement file."""
    from django.db.models import F, Value
    from django.db.models.functions import Replace

    from .models import text_reference_lookups

    if not old_name or old_name == new_name:
        return 0
    updated = 0
    for model, fields, condition in text_reference_lookups(old_name):
        updates = {f: Replace(F(f), Value(old_name), Value(new_name)) for f in fields}
        updated += model._default_manager.filter(condition).update(**updates)
    return updated


def _delete_paths(paths: list[str]) -> None:
    from django.core.files.storage import default_storage

    for path in paths:
        try:
            if path and default_storage.exists(path):
                default_storage.delete(path)
        except OSError:  # pragma: no cover - log and continue
            logger.warning("Could not delete media file %s", path, exc_info=True)


def delete_asset_files(asset: MediaAsset) -> None:
    paths = [p for p in (asset.file.name, asset.thumbnail.name) if p]
    transaction.on_commit(lambda: _delete_paths(paths))


def delete_unused_assets(assets) -> int:
    """Delete the given assets that are no longer referenced anywhere."""
    deleted = 0
    for asset in assets:
        if asset is None or not MediaAsset.objects.filter(pk=asset.pk).exists():
            continue
        if not asset.is_in_use:
            asset.delete()
            deleted += 1
    return deleted
