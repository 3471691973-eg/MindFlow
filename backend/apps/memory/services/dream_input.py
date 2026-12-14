"""Incremental Dreaming input: new completed user messages since the cursor.

``Message.id`` is a PostgreSQL BigAutoField (monotonic), so ``id > cursor`` is a
sound ordering key. ``created_at`` of the newest processed message is stored too
so a future non-integer key can be added without losing the cursor.
"""

from __future__ import annotations

from apps.ai.models import Message


def collect_new_messages(user, state, *, limit: int):
    queryset = Message.objects.filter(
        user=user,
        role=Message.Role.USER,
        status=Message.Status.COMPLETED,
        conversation__deleted_at__isnull=True,
    )
    if state is not None and state.last_message_id:
        queryset = queryset.filter(id__gt=state.last_message_id)
    return list(queryset.order_by("id")[:limit])
