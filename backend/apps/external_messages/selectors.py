"""Read selectors for external messages."""

from __future__ import annotations

from django.db.models import Q

from .models import ExternalMessage, MessageSyncRecord


def list_messages(
    user,
    *,
    source: str | None = None,
    app_package: str | None = None,
    conversation_id: str | None = None,
    ai_status: str | None = None,
    since=None,
    before=None,
    search: str | None = None,
):
    queryset = (
        ExternalMessage.objects.select_related("source")
        .filter(user=user, deleted_at__isnull=True)
        .order_by("-received_at", "-id")
    )
    if source:
        queryset = queryset.filter(source__kind=source)
    if app_package:
        queryset = queryset.filter(app_package=app_package)
    if conversation_id:
        queryset = queryset.filter(conversation_id=conversation_id)
    if ai_status:
        queryset = queryset.filter(ai_status=ai_status)
    if since:
        queryset = queryset.filter(received_at__gte=since)
    if before:
        queryset = queryset.filter(received_at__lt=before)
    if search:
        queryset = queryset.filter(
            Q(content__icontains=search)
            | Q(sender_name__icontains=search)
            | Q(conversation_title__icontains=search)
        )
    return queryset


def get_message(user, message_id: int):
    return (
        ExternalMessage.objects.select_related("source")
        .filter(user=user, id=message_id, deleted_at__isnull=True)
        .first()
    )


def get_sync_record(user, record_id: int):
    return MessageSyncRecord.objects.select_related("source").filter(
        user=user, id=record_id
    ).first()
