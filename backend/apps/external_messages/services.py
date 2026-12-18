"""Message ingestion and sync services."""

from __future__ import annotations

import hashlib
from datetime import timezone as dt_timezone

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import ExternalMessage, MessageSource, MessageSyncRecord

SOURCE_NAMES = {
    MessageSource.Kind.ANDROID_NOTIFICATION: "手机通知",
    MessageSource.Kind.ANDROID_SHARE: "手机分享",
    MessageSource.Kind.DINGTALK: "钉钉（DWS）",
    MessageSource.Kind.FEISHU: "飞书",
}


def get_or_create_source(user, kind: str) -> MessageSource:
    name = SOURCE_NAMES.get(kind, kind)
    source, _ = MessageSource.objects.get_or_create(
        user=user,
        kind=kind,
        name=name,
        deleted_at__isnull=True,
        defaults={"is_enabled": True},
    )
    return source


def compute_dedup_hash(*, sender: str, content: str, received_at, conversation_id: str) -> str:
    raw = "\x1f".join(
        [
            (sender or "").strip(),
            (content or "").strip(),
            received_at.isoformat() if received_at else "",
            (conversation_id or "").strip(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def find_existing(user, source, *, external_id, client_message_id):
    if external_id:
        existing = (
            ExternalMessage.objects.filter(
                source=source,
                external_id=external_id,
                deleted_at__isnull=True,
            )
            .only("id")
            .first()
        )
        if existing:
            return existing
    if client_message_id:
        return (
            ExternalMessage.objects.filter(user=user, client_message_id=client_message_id)
            .only("id")
            .first()
        )
    return None


def _aware(value):
    if value is not None and timezone.is_naive(value):
        return timezone.make_aware(value, dt_timezone.utc)
    return value


def _maybe_schedule(message):
    try:
        from .m7.scheduler import schedule_for_message

        schedule_for_message(message)
    except Exception:  # noqa: BLE001 - analysis scheduling must not block ingest
        import logging

        logging.getLogger(__name__).warning(
            "analysis_schedule_failed message_id=%s", message.id
        )


def _apply_duplicate_update(existing, data, content: str) -> bool:
    """Apply edit/recall updates reported on an otherwise duplicate message.

    Returns True when the stored message changed and needs re-analysis.
    """
    changed = False
    update_fields = []
    if "sent_at" in data and data.get("sent_at") and existing.sent_at != _aware(data["sent_at"]):
        existing.sent_at = _aware(data["sent_at"])
        update_fields.append("sent_at")
        changed = True
    if data.get("is_recalled") and not existing.is_recalled:
        existing.is_recalled = True
        existing.recalled_at = _aware(data.get("recalled_at")) or timezone.now()
        existing.filter_reason = "recalled"
        update_fields.extend(["is_recalled", "recalled_at", "filter_reason"])
        changed = True
    if data.get("is_edited") and content and content != existing.content:
        existing.content = content
        existing.dedup_hash = compute_dedup_hash(
            sender=existing.sender_name or "",
            content=content,
            received_at=existing.received_at,
            conversation_id=existing.conversation_id or "",
        )
        existing.is_edited = True
        existing.edited_at = _aware(data.get("edited_at")) or timezone.now()
        update_fields.extend(["content", "dedup_hash", "is_edited", "edited_at"])
        changed = True
    if changed:
        existing.ai_status = ExternalMessage.AIStatus.PENDING
        existing.ai_processed_at = None
        existing.filter_reason = "recalled" if existing.is_recalled else None
        update_fields.extend(["ai_status", "ai_processed_at", "filter_reason", "updated_at"])
        existing.save(update_fields=update_fields)
    return changed


def ingest_item(user, source, data):
    """Ingest one validated item. Returns (status, object_or_none, error_code).

    Permission is checked inside the write transaction while holding the
    authorization row lock, so a concurrent revoke/pause cannot slip between
    the check and the insert/update.
    """
    from .m7.authorization import lock_upload_allowed

    conversation_id = data.get("conversation_id") or None
    message = None
    existing = None
    duplicate = False
    duplicate_changed = False
    try:
        with transaction.atomic():
            if not lock_upload_allowed(user.id, source.kind, conversation_id):
                return "rejected", None, "CONVERSATION_UNAUTHORIZED"
            existing = find_existing(
                user,
                source,
                external_id=data.get("external_id") or None,
                client_message_id=data.get("client_message_id"),
            )
            if existing:
                duplicate = True
                duplicate_changed = _apply_duplicate_update(
                    existing, data, data.get("content", "")
                )
            else:
                received_at = data["received_at"]
                if timezone.is_naive(received_at):
                    received_at = timezone.make_aware(received_at, dt_timezone.utc)
                sent_at = _aware(data.get("sent_at"))
                content = data.get("content", "")
                message = ExternalMessage.objects.create(
                    user=user,
                    source=source,
                    external_id=data.get("external_id") or None,
                    client_message_id=data.get("client_message_id"),
                    app_package=data.get("app_package") or None,
                    app_name=data.get("app_name") or None,
                    sender_id=data.get("sender_id") or None,
                    sender_name=data.get("sender_name") or None,
                    conversation_id=conversation_id,
                    conversation_type=data.get(
                        "conversation_type", ExternalMessage.ConversationType.UNKNOWN
                    ),
                    conversation_title=data.get("conversation_title") or None,
                    content=content,
                    content_type=data.get(
                        "content_type", ExternalMessage.ContentType.TEXT
                    ),
                    received_at=received_at,
                    sent_at=sent_at,
                    is_edited=bool(data.get("is_edited")),
                    edited_at=_aware(data.get("edited_at")),
                    is_recalled=bool(data.get("is_recalled")),
                    recalled_at=_aware(data.get("recalled_at")),
                    dedup_hash=compute_dedup_hash(
                        sender=data.get("sender_name", ""),
                        content=content,
                        received_at=received_at,
                        conversation_id=data.get("conversation_id", ""),
                    ),
                    metadata=data.get("metadata") or {},
                    attachments=data.get("attachments") or [],
                )
    except IntegrityError:
        existing = find_existing(
            user,
            source,
            external_id=data.get("external_id") or None,
            client_message_id=data.get("client_message_id"),
        )
        if existing:
            return "duplicate", existing, None
        return "rejected", None, "IDEMPOTENCY_CONFLICT"

    if duplicate:
        if duplicate_changed:
            _maybe_schedule(existing)
        return "duplicate", existing, None

    _maybe_schedule(message)
    return "created", message, None

def create_sync_record(user, source_kind: str, data) -> MessageSyncRecord:
    source = get_or_create_source(user, source_kind)
    status = data.get("status") or MessageSyncRecord.Status.QUEUED
    record = MessageSyncRecord.objects.create(
        user=user,
        source=source,
        mode=data.get("mode", MessageSyncRecord.Mode.HISTORY),
        conversation_id=data.get("conversation_id") or None,
        status=status,
        cursor=data.get("cursor") or {},
        items_fetched=data.get("items_fetched", 0),
        items_created=data.get("items_created", 0),
        duplicates=data.get("duplicates", 0),
        failures=data.get("failures", 0),
        complete=data.get("complete", False),
        error_code=data.get("error_code") or None,
        error_message=data.get("error_message") or None,
        started_at=timezone.now() if status in {
            MessageSyncRecord.Status.RUNNING,
            MessageSyncRecord.Status.SUCCEEDED,
            MessageSyncRecord.Status.PARTIAL,
            MessageSyncRecord.Status.FAILED,
        } else None,
        finished_at=timezone.now() if status in {
            MessageSyncRecord.Status.SUCCEEDED,
            MessageSyncRecord.Status.PARTIAL,
            MessageSyncRecord.Status.FAILED,
            MessageSyncRecord.Status.CANCELLED,
        } else None,
    )
    return record
