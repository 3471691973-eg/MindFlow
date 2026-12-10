from __future__ import annotations

from django.db import transaction

from apps.memory.models import (
    MemoryAuditLog,
    MemoryCandidate,
    MemoryEntry,
    MemoryNeverMention,
    MemoryProfile,
    MemoryProfileSnapshot,
    MemorySettings,
)


def purge_user_data(user, *, delete_account: bool = False) -> dict:
    """Delete all conversation and memory data for a user.

    This is a service-level primitive for a future explicitly confirmed
    "delete my data" endpoint. It must not be wired to a destructive endpoint
    without an additional confirmation flow.
    """
    with transaction.atomic():
        counts = {
            "memory_audit_logs": MemoryAuditLog.objects.filter(user=user).delete()[0],
            "never_mention": MemoryNeverMention.objects.filter(user=user).delete()[0],
            "candidates": MemoryCandidate.objects.filter(user=user).delete()[0],
            "profile_snapshots": MemoryProfileSnapshot.objects.filter(user=user).delete()[0],
            "profiles": MemoryProfile.objects.filter(user=user).delete()[0],
            "settings": MemorySettings.objects.filter(user=user).delete()[0],
            "entries": MemoryEntry.objects.filter(user=user).delete()[0],
        }
        # Conversations cascade to messages; delete them last.
        counts["conversations"] = user.ai_conversations.all().delete()[0]
        if delete_account:
            user.delete()
            counts["account"] = 1
    return counts
