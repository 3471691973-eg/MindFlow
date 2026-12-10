from django.utils import timezone


def soft_delete_user(user):
    """Soft-delete a user and keep authentication flags consistent."""
    user.is_active = False
    user.deleted_at = timezone.now()
    user.save(update_fields=["is_active", "deleted_at", "updated_at"])
    return user
