"""PostgreSQL -> Qdrant synchronization.

Rows are written to ``memory_vector_docs`` inside the same database transaction
as the memory mutation, then a worker pushes them to Qdrant. If Qdrant or the
embedding service is down, rows stay pending and are retried; memory writes and
chat are unaffected.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.memory.models import MemoryEntry, MemoryVectorDoc

from . import get_embedder, get_store, stable_point_id, vector_enabled

logger = logging.getLogger(__name__)


class VectorSyncError(Exception):
    pass


def _is_deletable(entry: MemoryEntry) -> bool:
    return entry.deleted_at is not None or entry.status != MemoryEntry.Status.ACTIVE


def mark_entry_dirty(entry: MemoryEntry, *, force: bool = False) -> None:
    if not vector_enabled():
        return
    delete = _is_deletable(entry)
    target_status = (
        MemoryVectorDoc.Status.DELETE_PENDING if delete else MemoryVectorDoc.Status.PENDING
    )
    target_hash = "" if delete else entry.content_hash
    point_id = stable_point_id(entry.id)

    doc = MemoryVectorDoc.objects.filter(entry=entry).first()
    if doc is not None:
        if not force:
            if delete and doc.status == MemoryVectorDoc.Status.DELETED:
                return
            if (
                not delete
                and doc.status == MemoryVectorDoc.Status.SYNCED
                and doc.content_hash == target_hash
            ):
                return
        doc.user_id = entry.user_id
        doc.point_id = point_id
        doc.content_hash = target_hash
        doc.status = target_status
        doc.attempts = 0
        doc.error_code = ""
        doc.save(
            update_fields=[
                "user_id",
                "point_id",
                "content_hash",
                "status",
                "attempts",
                "error_code",
                "updated_at",
            ]
        )
        return

    MemoryVectorDoc.objects.create(
        entry=entry,
        user_id=entry.user_id,
        point_id=point_id,
        content_hash=target_hash,
        status=target_status,
    )


def recover_stale(*, now=None) -> int:
    current = now or timezone.now()
    cutoff = current - timedelta(minutes=settings.MEMORY_VECTOR_SYNC_STALE_MINUTES)
    stale = MemoryVectorDoc.objects.filter(
        status=MemoryVectorDoc.Status.PROCESSING,
        updated_at__lt=cutoff,
    )
    count = 0
    for doc in stale:
        doc.status = (
            MemoryVectorDoc.Status.DELETE_PENDING
            if not doc.content_hash
            else MemoryVectorDoc.Status.PENDING
        )
        doc.save(update_fields=["status", "updated_at"])
        count += 1
    return count


def claim_doc() -> MemoryVectorDoc | None:
    with transaction.atomic():
        doc = (
            MemoryVectorDoc.objects.select_for_update(skip_locked=True)
            .filter(
                status__in=[
                    MemoryVectorDoc.Status.PENDING,
                    MemoryVectorDoc.Status.DELETE_PENDING,
                    MemoryVectorDoc.Status.FAILED,
                ],
                attempts__lt=settings.MEMORY_VECTOR_SYNC_MAX_ATTEMPTS,
            )
            .order_by("updated_at", "id")
            .first()
        )
        if doc is None:
            return None
        doc.status = MemoryVectorDoc.Status.PROCESSING
        doc.attempts += 1
        doc.save(update_fields=["status", "attempts", "updated_at"])
        return doc


def _payload(entry: MemoryEntry) -> dict:
    return {
        "user_id": entry.user_id,
        "entry_id": entry.id,
        "category": entry.category,
        "importance": entry.importance,
        "status": entry.status,
        "content_hash": entry.content_hash,
        "updated_at": entry.updated_at.isoformat(),
    }


_UNSET = object()


def _finish(
    doc: MemoryVectorDoc,
    *,
    status: str,
    claimed_at,
    content_hash=_UNSET,
    error_code: str = "",
    mark_synced: bool = False,
) -> bool:
    """Optimistically finish a claimed doc.

    A concurrent write may have reset the doc to ``pending`` while the worker
    was talking to Qdrant. The conditional update keeps that newer state instead
    of overwriting it with a stale ``synced``/``failed`` marker.
    """
    fields: dict = {
        "status": status,
        "error_code": error_code,
        "updated_at": timezone.now(),
    }
    if content_hash is not _UNSET:
        fields["content_hash"] = content_hash
    if mark_synced:
        fields["last_synced_at"] = timezone.now()
    updated = MemoryVectorDoc.objects.filter(
        pk=doc.pk,
        status=MemoryVectorDoc.Status.PROCESSING,
        updated_at=claimed_at,
    ).update(**fields)
    return updated == 1


def process_doc(doc: MemoryVectorDoc, *, store=None, embedder=None) -> str:
    store = store or get_store()
    embedder = embedder or get_embedder()
    claimed_at = doc.updated_at
    try:
        entry = MemoryEntry.objects.filter(pk=doc.entry_id).first()
        if entry is None:
            if store.available:
                store.delete(doc.point_id)
            return (
                "deleted"
                if _finish(
                    doc,
                    status=MemoryVectorDoc.Status.DELETED,
                    claimed_at=claimed_at,
                    content_hash="",
                )
                else "stale"
            )

        if _is_deletable(entry):
            if store.available:
                store.delete(doc.point_id)
            return (
                "deleted"
                if _finish(
                    doc,
                    status=MemoryVectorDoc.Status.DELETED,
                    claimed_at=claimed_at,
                    content_hash="",
                    mark_synced=True,
                )
                else "stale"
            )

        if embedder is None:
            raise VectorSyncError("embedding service is not configured")
        vector = embedder.embed_one(entry.text)
        store.upsert(point_id=doc.point_id, vector=vector, payload=_payload(entry))
        return (
            "synced"
            if _finish(
                doc,
                status=MemoryVectorDoc.Status.SYNCED,
                claimed_at=claimed_at,
                content_hash=entry.content_hash,
                mark_synced=True,
            )
            else "stale"
        )
    except Exception as exc:  # noqa: BLE001 - persisted failure is the contract
        logger.warning(
            "memory_vector_sync_failed doc_id=%s attempts=%s error=%s",
            doc.id,
            doc.attempts,
            exc.__class__.__name__,
        )
        if _finish(
            doc,
            status=MemoryVectorDoc.Status.FAILED,
            claimed_at=claimed_at,
            error_code=exc.__class__.__name__[:50],
        ):
            return "failed"
        return "stale"


def sync_once(*, limit: int | None = None, store=None, embedder=None) -> dict:
    counters = {"claimed": 0, "synced": 0, "deleted": 0, "failed": 0, "stale": 0}
    recover_stale()
    store = store or get_store()
    embedder = embedder or get_embedder()
    if not store.available:
        return counters
    batch_limit = limit or settings.MEMORY_VECTOR_SYNC_BATCH_SIZE
    while counters["claimed"] < batch_limit:
        doc = claim_doc()
        if doc is None:
            break
        counters["claimed"] += 1
        outcome = process_doc(doc, store=store, embedder=embedder)
        if outcome in counters:
            counters[outcome] += 1
    return counters


def pending_count(user=None) -> dict:
    from django.db.models import Count

    queryset = MemoryVectorDoc.objects.all()
    if user is not None:
        queryset = queryset.filter(user=user)
    counts = {status: 0 for status in MemoryVectorDoc.Status.values}
    for row in queryset.values("status").annotate(total=Count("id")):
        counts[row["status"]] = row["total"]
    return counts
