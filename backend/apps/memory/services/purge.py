from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction

from apps.memory.models import (
    MemoryAuditLog,
    MemoryCandidate,
    MemoryDreamingRun,
    MemoryDreamingState,
    MemoryEntry,
    MemoryExtractionJob,
    MemoryNeverMention,
    MemoryOperation,
    MemoryProfile,
    MemoryProfileSnapshot,
    MemorySettings,
    MemoryVectorDoc,
)

logger = logging.getLogger(__name__)


def purge_user_data(user, *, delete_account: bool = False) -> dict:
    """Delete all conversation and memory data for a user.

    This is a service-level primitive for an explicitly confirmed "delete my
    data" endpoint. It must not be wired to a destructive endpoint without an
    additional confirmation flow.

    PostgreSQL deletion is the safety guarantee: once rows are gone, even a
    stale Qdrant point cannot be recalled because every vector hit is re-verified
    against PostgreSQL. Qdrant deletion is best-effort; a later reconcile run
    removes any leftovers.
    """
    if settings.MEMORY_VECTOR_ENABLED:
        try:
            from apps.memory.services.vector import get_store

            store = get_store()
            if store.available:
                store.delete_user(int(user.id))
        except Exception as exc:  # noqa: BLE001 - never block a data purge
            logger.warning("memory_vector_purge_failed: %s", exc.__class__.__name__)

    with transaction.atomic():
        counts = {
            "memory_audit_logs": MemoryAuditLog.objects.filter(user=user).delete()[0],
            "never_mention": MemoryNeverMention.objects.filter(user=user).delete()[0],
            "operations": MemoryOperation.objects.filter(user=user).delete()[0],
            "dreaming_runs": MemoryDreamingRun.objects.filter(user=user).delete()[0],
            "dreaming_state": MemoryDreamingState.objects.filter(user=user).delete()[0],
            "vector_docs": MemoryVectorDoc.objects.filter(user=user).delete()[0],
            "candidates": MemoryCandidate.objects.filter(user=user).delete()[0],
            "profile_snapshots": MemoryProfileSnapshot.objects.filter(user=user).delete()[0],
            "profiles": MemoryProfile.objects.filter(user=user).delete()[0],
            "settings": MemorySettings.objects.filter(user=user).delete()[0],
            "entries": MemoryEntry.objects.filter(user=user).delete()[0],
            "extraction_jobs": MemoryExtractionJob.objects.filter(user=user).delete()[0],
        }
        # Conversations cascade to messages; delete them last.
        counts["conversations"] = user.ai_conversations.all().delete()[0]
        if delete_account:
            user.delete()
            counts["account"] = 1
    return counts
