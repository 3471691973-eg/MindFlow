"""Idempotent, retryable memory operation queue (DB-backed, no Celery).

Dreaming enqueues operations; a worker claims them with
``SELECT ... FOR UPDATE SKIP LOCKED``. Execution always goes through
``auto_write``/``write`` so validation cannot be bypassed.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.memory.models import MemoryEntry, MemoryOperation
from apps.memory.services import auto_write
from apps.memory.services import write as write_service

logger = logging.getLogger(__name__)


def make_key(
    *,
    user_id: int,
    operation_type: str,
    source_message_id: int | None,
    content_hash: str,
) -> str:
    raw = f"memory-op:{user_id}:{operation_type}:{source_message_id or 0}:{content_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def enqueue(
    *,
    user,
    operation_type: str,
    payload: dict,
    idempotency_key: str,
    source_message=None,
    target_entry=None,
    reason: str = "",
    max_attempts: int | None = None,
) -> tuple[MemoryOperation, bool]:
    op, created = MemoryOperation.objects.get_or_create(
        idempotency_key=idempotency_key,
        defaults={
            "user": user,
            "operation_type": operation_type,
            "payload": payload,
            "source_message": source_message,
            "target_entry": target_entry,
            "reason": reason[:120],
            "max_attempts": max_attempts or settings.MEMORY_OPERATION_MAX_ATTEMPTS,
        },
    )
    return op, created


def enqueue_candidate(
    *,
    user,
    candidate: dict,
    source_message=None,
    source_content: str = "",
    reason: str = "",
) -> MemoryOperation:
    operation_type = MemoryOperation.OpType.ADD
    from apps.memory.utils import text_hash

    key = make_key(
        user_id=user.id,
        operation_type=operation_type,
        source_message_id=getattr(source_message, "id", None),
        content_hash=text_hash(candidate.get("text", "")),
    )
    op, _ = enqueue(
        user=user,
        operation_type=operation_type,
        payload={
            "candidate": candidate,
            "source_content": source_content,
            "source_message_id": getattr(source_message, "id", None),
        },
        idempotency_key=key,
        source_message=source_message,
        reason=reason,
    )
    return op


def recover_stale(*, now=None) -> int:
    current = now or timezone.now()
    cutoff = current - timedelta(minutes=settings.MEMORY_OPERATION_STALE_MINUTES)
    return MemoryOperation.objects.filter(
        status=MemoryOperation.Status.PROCESSING,
        updated_at__lt=cutoff,
    ).update(status=MemoryOperation.Status.PENDING, updated_at=current)


def claim_operation(*, exclude_ids=()) -> MemoryOperation | None:
    with transaction.atomic():
        queryset = (
            MemoryOperation.objects.select_for_update(skip_locked=True)
            .filter(
                status__in=[
                    MemoryOperation.Status.PENDING,
                    MemoryOperation.Status.FAILED,
                ],
                attempts__lt=settings.MEMORY_OPERATION_MAX_ATTEMPTS,
            )
            .order_by("created_at", "id")
        )
        if exclude_ids:
            queryset = queryset.exclude(id__in=exclude_ids)
        op = queryset.first()
        if op is None:
            return None
        op.status = MemoryOperation.Status.PROCESSING
        op.attempts += 1
        op.error_code = ""
        op.save(update_fields=["status", "attempts", "error_code", "updated_at"])
        return op


def claim_specific_operation(op: MemoryOperation) -> bool:
    """Atomically claim one operation by id (used by Dreaming).

    Returns False if another worker already took it or it is terminal, so the
    caller must not execute it a second time.
    """
    updated = MemoryOperation.objects.filter(
        pk=op.pk,
        status__in=[MemoryOperation.Status.PENDING, MemoryOperation.Status.FAILED],
        attempts__lt=F("max_attempts"),
    ).update(
        status=MemoryOperation.Status.PROCESSING,
        attempts=F("attempts") + 1,
        error_code="",
        updated_at=timezone.now(),
    )
    if not updated:
        return False
    op.refresh_from_db()
    return True


def execute_operation(op: MemoryOperation) -> dict:
    if op.status in (MemoryOperation.Status.SUCCEEDED, MemoryOperation.Status.SKIPPED):
        return {"outcome": "skipped"}

    payload = op.payload or {}
    source_message = op.source_message
    source_content = payload.get("source_content", "")
    if source_message is not None:
        from django.core.exceptions import ObjectDoesNotExist

        try:
            source_message = type(source_message).objects.get(pk=source_message.pk)
        except ObjectDoesNotExist:
            source_message = None
        if source_message is not None:
            source_content = source_content or source_message.content

    if op.operation_type in (MemoryOperation.OpType.ADD, MemoryOperation.OpType.UPDATE):
        candidate = payload.get("candidate")
        if not isinstance(candidate, dict) or not candidate.get("text"):
            return {"outcome": "skipped", "reason": "empty_payload"}
        decision = auto_write.decide(
            op.user,
            candidate,
            source_content=source_content,
            relation_hint=payload.get("relation_hint"),
        )
        result = auto_write.apply(
            op.user,
            decision,
            source_conversation=getattr(source_message, "conversation", None),
            source_message=source_message,
        )
        return {"outcome": result.get("action", "ok"), "result": result}

    if op.operation_type == MemoryOperation.OpType.ARCHIVE:
        entry = MemoryEntry.objects.filter(
            user=op.user, id=payload.get("entry_id"), deleted_at__isnull=True
        ).first()
        if entry is None or entry.status != MemoryEntry.Status.ACTIVE:
            return {"outcome": "skipped", "reason": "not_active"}
        write_service.archive_entry(op.user, entry)
        return {"outcome": "archived"}

    if op.operation_type == MemoryOperation.OpType.DELETE:
        entry = MemoryEntry.objects.filter(
            user=op.user, id=payload.get("entry_id")
        ).first()
        if entry is None or entry.deleted_at is not None:
            return {"outcome": "skipped", "reason": "already_deleted"}
        write_service.soft_delete_entry(op.user, entry)
        return {"outcome": "deleted"}

    return {"outcome": "skipped", "reason": "unknown_type"}


def process_operation(op: MemoryOperation) -> str:
    if op.status in (MemoryOperation.Status.SUCCEEDED, MemoryOperation.Status.SKIPPED):
        return "skipped"
    if op.status in (MemoryOperation.Status.PENDING, MemoryOperation.Status.FAILED):
        # Direct execution (Dreaming) has not gone through ``claim_operation``.
        if op.attempts >= op.max_attempts:
            return "failed"
        op.attempts += 1
        op.save(update_fields=["attempts", "updated_at"])
    try:
        result = execute_operation(op)
        if result["outcome"] == "skipped":
            op.status = MemoryOperation.Status.SKIPPED
        else:
            op.status = MemoryOperation.Status.SUCCEEDED
        op.error_code = ""
        op.completed_at = timezone.now()
        op.save(update_fields=["status", "error_code", "completed_at", "updated_at"])
        return result["outcome"]
    except Exception as exc:  # noqa: BLE001 - persisted failure is the contract
        code = getattr(exc, "code", exc.__class__.__name__)
        op.status = MemoryOperation.Status.FAILED
        op.error_code = str(code)[:50]
        op.save(update_fields=["status", "error_code", "updated_at"])
        logger.warning(
            "memory_operation_failed op_id=%s attempts=%s error=%s",
            op.id,
            op.attempts,
            code,
        )
        return "failed"


def process_pending_operations(*, limit: int | None = None) -> dict:
    counters = {"claimed": 0, "succeeded": 0, "failed": 0, "skipped": 0}
    recover_stale()
    batch_limit = limit or settings.MEMORY_OPERATION_BATCH_SIZE
    attempted: set[int] = set()
    while counters["claimed"] < batch_limit:
        op = claim_operation(exclude_ids=attempted)
        if op is None:
            break
        attempted.add(op.id)
        counters["claimed"] += 1
        outcome = process_operation(op)
        if outcome == "failed":
            counters["failed"] += 1
        elif outcome == "skipped":
            counters["skipped"] += 1
        else:
            counters["succeeded"] += 1
    return counters
