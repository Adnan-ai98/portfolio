"""Write-side helpers for portfolio content (ordering, project media)."""

from django.db import transaction
from django.db.models import Max

from apps.core.media import create_media_asset, delete_unused_assets
from apps.core.models import MediaAsset

from .models import Project, ProjectImage, Technology


def next_order(queryset) -> int:
    current = queryset.aggregate(m=Max("order"))["m"]
    return 0 if current is None else current + 1


@transaction.atomic
def move_item(obj, direction: str, scope_queryset) -> bool:
    """
    Move `obj` one step up/down within `scope_queryset`, renumbering the scope
    as 0..n-1 so that duplicate order values can never cause a no-op.
    """
    items = list(scope_queryset.order_by("order", "pk"))
    index = next((i for i, item in enumerate(items) if item.pk == obj.pk), None)
    if index is None:
        return False
    target = index - 1 if direction == "up" else index + 1
    if target < 0 or target >= len(items):
        return False
    items[index], items[target] = items[target], items[index]
    for position, item in enumerate(items):
        if item.order != position:
            type(item).objects.filter(pk=item.pk).update(order=position)
    return True


def add_project_screenshots(project: Project, uploads=(), library_assets=(), *, is_sample=False) -> int:
    start = next_order(project.images.all())
    count = 0
    for upload in uploads:
        asset = create_media_asset(upload, MediaAsset.Kind.IMAGE, MediaAsset.Folder.PROJECTS, is_sample=is_sample)
        ProjectImage.objects.create(project=project, asset=asset, order=start + count)
        count += 1
    for asset in library_assets:
        ProjectImage.objects.create(project=project, asset=asset, order=start + count)
        count += 1
    return count


@transaction.atomic
def delete_project(project: Project, delete_media: bool) -> int:
    """Delete a project; optionally delete its media files if nothing else uses them."""
    assets = project.media_assets()
    project.delete()
    return delete_unused_assets(assets) if delete_media else 0


def delete_orphan_technologies() -> int:
    deleted, _ = Technology.objects.filter(projects__isnull=True, experiences__isnull=True).delete()
    return deleted
