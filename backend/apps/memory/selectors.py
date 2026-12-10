from __future__ import annotations

from django.db.models import Q

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.memory.models import MemoryEntry


def get_entry(user, entry_id: int) -> MemoryEntry:
    entry = MemoryEntry.objects.filter(user=user, id=entry_id, deleted_at__isnull=True).first()
    if entry is None:
        raise AppError(code=error_codes.MEMORY_NOT_FOUND, message="记忆不存在", status=404)
    return entry


def list_entries(
    user,
    *,
    category: str | None = None,
    status: str | None = None,
    search: str | None = None,
    ordering: str = "-importance",
):
    queryset = MemoryEntry.objects.filter(user=user, deleted_at__isnull=True)
    if category:
        queryset = queryset.filter(category=category)
    if status:
        queryset = queryset.filter(status=status)
    if search:
        queryset = queryset.filter(Q(text__icontains=search) | Q(keywords__contains=[search]))
    allowed_ordering = {
        "importance",
        "-importance",
        "created_at",
        "-created_at",
        "updated_at",
        "-updated_at",
    }
    if ordering not in allowed_ordering:
        ordering = "-importance"
    return queryset.order_by(ordering, "-updated_at")
