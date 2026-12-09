from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import MediaAsset


@receiver(post_delete, sender=MediaAsset)
def remove_media_files(sender, instance: MediaAsset, **kwargs):
    """Delete the stored file + thumbnail once the database row is gone."""
    from .media import delete_asset_files

    delete_asset_files(instance)
