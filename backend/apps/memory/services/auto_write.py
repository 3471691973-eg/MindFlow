"""Automatic memory ingestion.

Flow: raw extraction -> sensitive screen -> deterministic confidence ->
relation classification -> auto write / pending candidate / drop.
Every real write goes through ``write.py``; nothing bypasses its validation.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.db import transaction

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.memory.models import MemoryCandidate, MemoryEntry
from apps.memory.sensitive import refusal
from apps.memory.services import settings as memory_settings
from apps.memory.services import write as write_service
from apps.memory.services.audit import log_action
from apps.memory.services.candidates import extract_raw_candidates
from apps.memory.services.confidence import score_candidate
from apps.memory.services.relations import RelationDecision, classify
from apps.memory.utils import text_hash

logger = logging.getLogger(__name__)

EMPTY_STATS = {
    "extracted": 0,
    "auto_written": 0,
    "updated": 0,
    "supplemented": 0,
    "pending": 0,
    "dropped": 0,
    "noop": 0,
    "rejected": 0,
}


@dataclass(frozen=True)
class Decision:
    action: str  # add | update | supplement | noop | conflict | pending | drop | reject
    candidate: dict
    confidence: float
    relation: RelationDecision
    auto_write_threshold: float
    pending_threshold: float


def _new_stats() -> dict:
    return dict(EMPTY_STATS)


def _bump(stats: dict, key: str) -> None:
    stats[key] = stats.get(key, 0) + 1


def decide(
    user,
    candidate: dict,
    *,
    source_content: str = "",
    relation_hint: str | None = None,
) -> Decision:
    """Pure-ish decision: reads existing entries, never writes."""
    eff = memory_settings.effective(user)

    reason = refusal(f"{candidate.get('text', '')}\n{candidate.get('evidence', '')}")
    if reason:
        return Decision(
            "reject",
            candidate,
            0.0,
            RelationDecision("noop", None, 0.0, "sensitive"),
            eff.auto_write_threshold,
            eff.pending_threshold,
        )

    hint = relation_hint or candidate.get("relation_hint") or None
    confidence = score_candidate(candidate, source_content=source_content)
    relation = classify(
        user,
        category=candidate["category"],
        text=candidate["text"],
        keywords=candidate.get("keywords"),
        relation_hint=hint,
        confidence=confidence,
    )
    if relation.action == "conflict":
        confidence = score_candidate(candidate, source_content=source_content, conflict=True)

    if relation.action == "noop":
        action = "noop"
    elif relation.action in {"conflict", "pending"}:
        action = "pending"
    elif confidence >= eff.auto_write_threshold and eff.auto_write_enabled:
        action = relation.action  # add | update | supplement
    elif confidence >= eff.pending_threshold:
        action = "pending"
    else:
        action = "drop"

    return Decision(
        action,
        candidate,
        confidence,
        relation,
        eff.auto_write_threshold,
        eff.pending_threshold,
    )


def _park_candidate(
    user,
    decision: Decision,
    *,
    source_conversation=None,
    source_message=None,
    extra_metadata: dict | None = None,
) -> MemoryCandidate | None:
    candidate = decision.candidate
    content_hash = text_hash(candidate["text"])
    existing = MemoryCandidate.objects.filter(
        user=user,
        content_hash=content_hash,
        status=MemoryCandidate.Status.PENDING,
    ).first()
    if existing is not None:
        return existing

    metadata = {
        "extracted_by": "ai",
        "basis": candidate.get("basis"),
        "scope": candidate.get("scope"),
        "relation": decision.relation.action,
        "relation_reason": decision.relation.reason,
        "relation_target_id": decision.relation.target.id if decision.relation.target else None,
        "confidence": decision.confidence,
        "temporal_context": candidate.get("temporal_context") or "",
    }
    if extra_metadata:
        metadata.update(extra_metadata)
    return MemoryCandidate.objects.create(
        user=user,
        category=candidate["category"],
        text=candidate["text"],
        keywords=candidate.get("keywords") or [],
        importance=candidate.get("importance", 5),
        confidence=decision.confidence,
        basis=candidate.get("basis", "inferred"),
        scope=candidate.get("scope", "self"),
        evidence=(candidate.get("evidence") or candidate["text"])[:60],
        source_type=MemoryEntry.SourceType.USER_STATED,
        source_conversation=source_conversation,
        source_message=source_message,
        content_hash=content_hash,
        metadata=metadata,
    )


def apply(
    user,
    decision: Decision,
    *,
    source_conversation=None,
    source_message=None,
) -> dict:
    """Execute one decision. Returns a small result dict (no memory body)."""
    candidate = decision.candidate
    result = {
        "action": decision.action,
        "confidence": decision.confidence,
        "relation": decision.relation.action,
        "entry_id": None,
        "candidate_id": None,
        "target_entry_id": decision.relation.target.id if decision.relation.target else None,
    }

    if decision.action == "reject":
        log_action(
            user=user,
            action="memory_rejected_sensitive",
            target_type="memory_candidate",
            details={"category": candidate.get("category")},
        )
        return result

    if decision.action in {"noop", "drop"}:
        log_action(
            user=user,
            action="memory_noop" if decision.action == "noop" else "memory_dropped_low_confidence",
            target_type="memory_candidate",
            details={
                "category": candidate.get("category"),
                "confidence": decision.confidence,
                "relation": decision.relation.action,
            },
        )
        return result

    if decision.action == "pending":
        parked = _park_candidate(
            user,
            decision,
            source_conversation=source_conversation,
            source_message=source_message,
        )
        if parked is not None:
            result["candidate_id"] = parked.id
        log_action(
            user=user,
            action="memory_pending_candidate",
            target_type="memory_candidate",
            target_id=parked.id if parked else "",
            details={
                "category": candidate.get("category"),
                "confidence": decision.confidence,
                "relation": decision.relation.action,
            },
        )
        return result

    # add | update | supplement
    metadata = {}
    if decision.action == "supplement":
        metadata["supplements"] = result["target_entry_id"]

    try:
        with transaction.atomic():
            entry, created = write_service.create_entry(
                user,
                text=candidate["text"],
                category=candidate["category"],
                keywords=candidate.get("keywords"),
                importance=candidate.get("importance", 5),
                confidence=decision.confidence,
                source_conversation=source_conversation,
                source_message=source_message,
                evidence=candidate.get("evidence", ""),
                metadata=metadata,
                enforce_capacity=decision.action != "update",
            )
            if (
                decision.action == "update"
                and created
                and decision.relation.target is not None
            ):
                write_service.supersede_entry(user, decision.relation.target, entry)
                result["action"] = "update"
            elif decision.action == "supplement" and created:
                result["action"] = "supplement"
            elif not created:
                result["action"] = "noop"
            result["entry_id"] = entry.id
    except AppError as exc:
        if exc.code == error_codes.MEMORY_DUPLICATE:
            result["action"] = "noop"
            return result
        if exc.code == error_codes.MEMORY_LIMIT_REACHED:
            parked = _park_candidate(
                user,
                decision,
                source_conversation=source_conversation,
                source_message=source_message,
                extra_metadata={"blocked": "capacity"},
            )
            result["action"] = "pending"
            result["candidate_id"] = parked.id if parked else None
            return result
        if exc.code == error_codes.MEMORY_SENSITIVE_REJECTED:
            result["action"] = "reject"
            return result
        raise

    log_action(
        user=user,
        action="memory_auto_written",
        target_type="memory_entry",
        target_id=result["entry_id"],
        details={
            "category": candidate.get("category"),
            "confidence": decision.confidence,
            "relation": decision.relation.action,
        },
    )
    return result


def ingest_candidates(
    user,
    candidates: list[dict],
    *,
    source_conversation=None,
    source_message=None,
    source_content: str | None = None,
) -> dict:
    stats = _new_stats()
    if not candidates:
        return stats
    if not memory_settings.can_write(user):
        # readonly/off must not create entries or candidates, even if a caller
        # invokes ingestion directly.
        return stats

    content = source_content if source_content is not None else (
        source_message.content if source_message is not None else ""
    )

    for candidate in candidates:
        _bump(stats, "extracted")
        decision = decide(
            user,
            candidate,
            source_content=content,
        )
        result = apply(
            user,
            decision,
            source_conversation=source_conversation,
            source_message=source_message,
        )
        action = result["action"]
        if action in {"add", "update", "supplement"}:
            _bump(stats, "auto_written")
            if action == "update":
                _bump(stats, "updated")
            elif action == "supplement":
                _bump(stats, "supplemented")
        elif action == "pending":
            _bump(stats, "pending")
        elif action == "noop":
            _bump(stats, "noop")
        elif action == "drop":
            _bump(stats, "dropped")
        elif action == "reject":
            _bump(stats, "rejected")
    return stats


def ingest_from_turn(user, user_message, *, llm_client=None) -> dict:
    """Worker entry point for one chat turn."""
    if not settings.AI_MEMORY_EXTRACTION_ENABLED:
        return _new_stats()
    if not memory_settings.can_write(user):
        return _new_stats()

    raw, _model = extract_raw_candidates(user, user_message, llm_client=llm_client)
    return ingest_candidates(
        user,
        raw,
        source_conversation=user_message.conversation,
        source_message=user_message,
        source_content=user_message.content,
    )
