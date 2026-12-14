from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.memory.models import MemoryEntry, MemoryProfile, MemoryProfileSnapshot
from apps.memory.services.matching import (
    filter_muted,
    get_never_mention_topics,
)

_CATEGORY_ORDER = {
    MemoryEntry.Category.IDENTITY: 0,
    MemoryEntry.Category.PREFERENCE: 1,
    MemoryEntry.Category.CONSTRAINT: 2,
    MemoryEntry.Category.GOALS: 3,
    MemoryEntry.Category.PROJECT: 4,
    MemoryEntry.Category.STACK: 5,
    MemoryEntry.Category.PEOPLE: 6,
    MemoryEntry.Category.STUDY: 7,
}


def active_entries(user):
    now = timezone.now()
    return MemoryEntry.objects.filter(
        user=user,
        status=MemoryEntry.Status.ACTIVE,
        deleted_at__isnull=True,
        never_mention=False,
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))


def context_entries(user):
    """Entries eligible for Profile/retrieval after never_mention filtering."""
    return filter_muted(active_entries(user), get_never_mention_topics(user))


def build_content(entries: list[MemoryEntry]) -> tuple[str, list[int]]:
    ordered = sorted(
        entries,
        key=lambda entry: (
            -entry.importance,
            _CATEGORY_ORDER.get(entry.category, 99),
            -entry.updated_at.timestamp(),
            entry.id,
        ),
    )
    lines: list[str] = []
    selected_ids: list[int] = []
    seen: set[str] = set()
    total = 0
    limit = settings.MEMORY_MAX_PROFILE_CHARS
    for entry in ordered:
        text = " ".join((entry.text or "").split())
        if not text or text in seen:
            continue
        if any(
            len(text) >= 8 and (text in existing or existing in text)
            for existing in lines
        ):
            # Avoid stacking a shorter duplicate of an already-included fact.
            continue
        addition = len(text) + (1 if lines else 0)
        if total + addition > limit:
            continue
        lines.append(text)
        selected_ids.append(entry.id)
        seen.add(text)
        total += addition
    return "\n".join(lines), selected_ids


def rebuild_profile(user, *, reason: str = "write") -> MemoryProfile:
    """Rebuild the derived profile from active entries; snapshot the old version."""
    with transaction.atomic():
        profile, created = MemoryProfile.objects.get_or_create(user=user)
        profile = MemoryProfile.objects.select_for_update().get(pk=profile.pk)
        entries = list(context_entries(user))
        content, source_ids = build_content(entries)

        if not created and (profile.version > 0 or profile.content):
            if profile.content != content or profile.source_entry_ids != source_ids:
                MemoryProfileSnapshot.objects.create(
                    user=user,
                    version=profile.version,
                    content=profile.content,
                    source_entry_ids=profile.source_entry_ids,
                    reason=reason,
                )
        elif created and content:
            # Keep the empty initial state as version 0 without a redundant snapshot.
            pass

        if profile.content != content or profile.source_entry_ids != source_ids or created:
            profile.content = content
            profile.source_entry_ids = source_ids
            profile.version += 1
            profile.generated_at = timezone.now()
            profile.save(
                update_fields=[
                    "content",
                    "source_entry_ids",
                    "version",
                    "generated_at",
                    "updated_at",
                ]
            )

        keep = settings.MEMORY_SNAPSHOT_KEEP
        stale_ids = list(
            MemoryProfileSnapshot.objects.filter(user=user)
            .order_by("-created_at")
            .values_list("id", flat=True)[keep:]
        )
        if stale_ids:
            MemoryProfileSnapshot.objects.filter(id__in=stale_ids).delete()
        return profile


def get_profile(user) -> MemoryProfile:
    profile, created = MemoryProfile.objects.get_or_create(user=user)
    if created:
        return rebuild_profile(user, reason="initial")
    current_ids = {entry.id for entry in context_entries(user)}
    if current_ids != set(profile.source_entry_ids or []):
        return rebuild_profile(user, reason="source_changed")
    return profile


def profile_usage(user) -> dict:
    profile = get_profile(user)
    entries = context_entries(user)
    return {
        "active_entries": len(entries),
        "entries_chars": sum(len(entry.text or "") for entry in entries),
        "profile_chars": len(profile.content or ""),
        "profile_limit": settings.MEMORY_MAX_PROFILE_CHARS,
    }
