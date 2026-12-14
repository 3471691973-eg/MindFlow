"""Consistency checking and index rebuild between PostgreSQL and Qdrant."""

from __future__ import annotations

from django.utils import timezone

from apps.memory.models import MemoryEntry, MemoryVectorDoc

from . import get_embedder, get_store
from .sync import mark_entry_dirty, sync_once


def _deletable(entry: MemoryEntry) -> bool:
    return entry.deleted_at is not None or entry.status != MemoryEntry.Status.ACTIVE


def reconcile(
    *,
    user=None,
    dry_run: bool = False,
    store=None,
    embedder=None,
) -> dict:
    store = store or get_store()
    embedder = embedder or get_embedder()
    counts = {
        "checked": 0,
        "missing": 0,
        "missing_remote": 0,
        "stale": 0,
        "delete_needed": 0,
        "repaired": 0,
        "skipped": 0,
    }
    if not store.available:
        counts["skipped"] = 1
        counts["reason"] = "vector store unavailable"
        return counts

    entries = MemoryEntry.objects.all()
    if user is not None:
        entries = entries.filter(user=user)

    for entry in entries.iterator(chunk_size=500):
        counts["checked"] += 1
        doc = MemoryVectorDoc.objects.filter(entry=entry).first()
        if _deletable(entry):
            if doc is None:
                continue
            if doc.status != MemoryVectorDoc.Status.DELETED:
                counts["delete_needed"] += 1
                if not dry_run:
                    store.delete(doc.point_id)
                    doc.status = MemoryVectorDoc.Status.DELETED
                    doc.content_hash = ""
                    doc.last_synced_at = timezone.now()
                    doc.save(
                        update_fields=[
                            "status",
                            "content_hash",
                            "last_synced_at",
                            "updated_at",
                        ]
                    )
                    counts["repaired"] += 1
            continue

        if doc is None:
            counts["missing"] += 1
            if not dry_run:
                mark_entry_dirty(entry)
                counts["repaired"] += 1
        elif (
            doc.status != MemoryVectorDoc.Status.SYNCED
            or doc.content_hash != entry.content_hash
        ):
            counts["stale"] += 1
            if not dry_run:
                mark_entry_dirty(entry)
                counts["repaired"] += 1
        elif not store.exists(doc.point_id):
            # The doc says synced but the point is gone (Qdrant data loss or a
            # manual deletion). Re-create it.
            counts["missing_remote"] += 1
            if not dry_run:
                mark_entry_dirty(entry, force=True)
                counts["repaired"] += 1

    if not dry_run and counts["repaired"]:
        counts["sync"] = sync_once(
            limit=counts["repaired"] + 1, store=store, embedder=embedder
        )
    return counts


def rebuild_user(user, *, store=None, embedder=None) -> dict:
    store = store or get_store()
    embedder = embedder or get_embedder()
    if store.available:
        store.delete_user(user.id)
    MemoryVectorDoc.objects.filter(user=user).delete()

    active = MemoryEntry.objects.filter(
        user=user,
        status=MemoryEntry.Status.ACTIVE,
        deleted_at__isnull=True,
    )
    total = 0
    for entry in active.iterator(chunk_size=500):
        mark_entry_dirty(entry)
        total += 1
    result = sync_once(limit=total + 1, store=store, embedder=embedder)
    return {"entries": total, "sync": result}
