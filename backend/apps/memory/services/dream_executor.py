"""Dreaming executor: idempotent operations plus maintenance."""

from __future__ import annotations

from django.conf import settings

from apps.memory.models import MemoryEntry, MemoryOperation
from apps.memory.services import operations
from apps.memory.services import write as write_service
from apps.memory.services.audit import log_action
from apps.memory.services.dream_planner import plan_for_message
from apps.memory.services.relations import _text_terms
from apps.memory.services.summary import active_entries
from apps.memory.utils import jaccard


def execute_candidates(user, message, candidates, *, stats: dict) -> None:
    for candidate in candidates:
        stats["candidates"] = stats.get("candidates", 0) + 1
        op = operations.enqueue_candidate(
            user=user,
            candidate=candidate,
            source_message=message,
            source_content=message.content,
            reason="dreaming",
        )
        stats["operations"] = stats.get("operations", 0) + 1
        if not operations.claim_specific_operation(op):
            # Another worker already owns it (or it is terminal). Do not
            # execute it twice.
            stats["skipped"] = stats.get("skipped", 0) + 1
            continue
        outcome = operations.process_operation(op)
        if outcome == "failed" and op.attempts >= op.max_attempts:
            # Do not block the cursor forever on a permanently failing item;
            # keep it visible in the audit log and the operation table.
            op.status = MemoryOperation.Status.SKIPPED
            op.error_code = op.error_code or "MAX_ATTEMPTS"
            op.save(update_fields=["status", "error_code", "updated_at"])
            log_action(
                user=user,
                action="memory_operation_exhausted",
                target_type="memory_operation",
                target_id=op.id,
                details={"attempts": op.attempts},
            )
            stats["skipped"] = stats.get("skipped", 0) + 1
            continue
        stats[outcome] = stats.get(outcome, 0) + 1
        if outcome != "failed":
            stats["succeeded"] = stats.get("succeeded", 0) + 1


def plan_and_execute(user, message, *, llm_client=None, stats: dict) -> None:
    candidates = plan_for_message(user, message, llm_client=llm_client)
    execute_candidates(user, message, candidates, stats=stats)


def expire_due(user, *, stats: dict) -> None:
    stats["expired"] = write_service.expire_due_entries(user)


def dedupe(user, *, stats: dict, threshold: float | None = None) -> int:
    """Merge near-identical active entries (conservative, high threshold)."""
    threshold = threshold or settings.MEMORY_DEDUPE_JACCARD
    entries = list(active_entries(user))
    if len(entries) < 2:
        stats["deduped"] = 0
        return 0

    superseded: set[int] = set()
    removed = 0
    for i, first in enumerate(entries):
        if first.id in superseded:
            continue
        for second in entries[i + 1 :]:
            if second.id in superseded:
                continue
            if first.category != second.category:
                continue
            overlap = jaccard(
                _text_terms(first.text, first.category),
                _text_terms(second.text, second.category),
            )
            if overlap < threshold:
                continue
            keep, drop = _pick_keeper(first, second)
            if drop.id in superseded:
                continue
            write_service.supersede_entry(user, drop, keep)
            superseded.add(drop.id)
            removed += 1
    stats["deduped"] = removed
    return removed


def _pick_keeper(first: MemoryEntry, second: MemoryEntry):
    first_key = (first.importance, first.updated_at.timestamp(), first.id)
    second_key = (second.importance, second.updated_at.timestamp(), second.id)
    return (first, second) if first_key >= second_key else (second, first)
