from __future__ import annotations

import json
import logging
import re

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.ai.llm import LLMMessage, get_llm_client
from apps.ai.llm.base import LLMError
from apps.ai.prompts import load_memory_extraction
from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.memory.models import MemoryCandidate, MemoryEntry
from apps.memory.sensitive import refusal
from apps.memory.services import settings as memory_settings
from apps.memory.services import write as write_service
from apps.memory.services.audit import log_action
from apps.memory.services.confidence import infer_basis, infer_scope
from apps.memory.utils import extract_keywords, normalize_text, text_hash

logger = logging.getLogger(__name__)

VALID_BASIS = {"explicit", "inferred"}
VALID_SCOPE = {"self", "other", "general"}
VALID_RELATION_HINTS = {"add", "update", "supplement", "conflict", "pending"}


def _parse_json(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("root is not an object")
    return data


def parse_candidates(raw_candidates) -> list[dict]:
    """Normalize untrusted model output into bounded candidate dicts."""
    if not isinstance(raw_candidates, list):
        raise ValueError("candidates is not a list")

    parsed: list[dict] = []
    for raw in raw_candidates[: settings.MEMORY_CANDIDATE_MAX_PER_TURN]:
        if not isinstance(raw, dict):
            continue
        category = str(raw.get("category", "")).strip()
        text = normalize_text(str(raw.get("text") or ""))
        if not category or not text:
            continue
        if category not in set(MemoryEntry.Category.values):
            continue
        if len(text) > settings.MEMORY_MAX_TEXT_CHARS:
            continue

        evidence = normalize_text(str(raw.get("evidence", "")))[:60]
        try:
            importance = int(raw.get("importance", 5))
        except (TypeError, ValueError):
            importance = 5
        if not 1 <= importance <= 10:
            importance = 5

        keywords = raw.get("keywords")
        if not isinstance(keywords, list) or not 2 <= len(keywords) <= 5:
            keywords = extract_keywords(text, category=category, limit=5)
        else:
            keywords = [str(item).strip()[:50] for item in keywords if str(item).strip()]
        if not 2 <= len(keywords) <= 5:
            keywords = extract_keywords(text, category=category, limit=5)

        candidate = {
            "category": category,
            "text": text,
            "keywords": keywords,
            "importance": importance,
            "evidence": evidence,
            "basis": infer_basis(raw),
            "scope": infer_scope(raw),
            "relation_hint": str(raw.get("relation_hint") or "").strip().lower(),
            "temporal_context": normalize_text(str(raw.get("temporal_context") or ""))[:60],
        }
        if candidate["relation_hint"] not in VALID_RELATION_HINTS:
            candidate["relation_hint"] = ""
        parsed.append(candidate)
    return parsed


def extract_raw_candidates(user, user_message, *, llm_client=None) -> tuple[list[dict], str]:
    """One LLM call: return parsed candidate dicts plus the model name."""
    client = llm_client or get_llm_client()
    response = client.chat(
        [
            LLMMessage(role="system", content=load_memory_extraction()),
            LLMMessage(role="user", content=f"用户原话：\n{user_message.content}"),
        ],
        temperature=0.2,
        max_tokens=800,
    )
    data = _parse_json(response.content)
    return parse_candidates(data.get("candidates")), response.model


def _extract_from_turn(user, user_message, *, llm_client=None) -> list[MemoryCandidate]:
    """Legacy raw path: extract candidates without auto-writing.

    Kept for explicit/manual review flows and existing callers. The chat worker
    uses ``auto_write.ingest_from_turn`` instead.
    """
    if not settings.AI_MEMORY_EXTRACTION_ENABLED:
        return []
    if memory_settings.get_mode(user) != "normal":
        return []

    parsed, model_name = extract_raw_candidates(
        user, user_message, llm_client=llm_client
    )

    created: list[MemoryCandidate] = []
    for candidate in parsed:
        reason = refusal(f"{candidate['text']}\n{candidate['evidence']}")
        if reason:
            logger.info("memory_candidate_skipped_sensitive")
            continue

        content_hash = text_hash(candidate["text"])
        if MemoryEntry.objects.filter(
            user=user,
            content_hash=content_hash,
            status=MemoryEntry.Status.ACTIVE,
            deleted_at__isnull=True,
        ).exists():
            continue
        if MemoryCandidate.objects.filter(user=user, content_hash=content_hash).exists():
            continue

        obj = MemoryCandidate.objects.create(
            user=user,
            category=candidate["category"],
            text=candidate["text"],
            keywords=candidate["keywords"],
            importance=candidate["importance"],
            evidence=candidate["evidence"] or candidate["text"][:60],
            basis=candidate["basis"],
            scope=candidate["scope"],
            source_type=MemoryEntry.SourceType.USER_STATED,
            source_conversation=user_message.conversation,
            source_message=user_message,
            content_hash=content_hash,
            metadata={
                "extracted_by": "ai",
                "model": model_name,
                "relation_hint": candidate["relation_hint"],
                "temporal_context": candidate["temporal_context"],
            },
        )
        created.append(obj)
    return created


def extract_from_turn(
    user,
    user_message,
    *,
    llm_client=None,
    raise_on_error: bool = False,
) -> list[MemoryCandidate]:
    """Extract candidates; by default errors are non-fatal for chat callers."""
    try:
        return _extract_from_turn(user, user_message, llm_client=llm_client)
    except (LLMError, ValueError, json.JSONDecodeError, TypeError) as exc:
        logger.warning("memory_candidate_extraction_failed: %s", exc.__class__.__name__)
        if raise_on_error:
            raise
        return []
    except Exception as exc:  # noqa: BLE001 - memory must not break chat
        logger.warning("memory_candidate_extraction_unexpected: %s", exc.__class__.__name__)
        if raise_on_error:
            raise
        return []


def confirm_candidate(user, candidate: MemoryCandidate):
    if candidate.user_id != user.id:
        raise AppError(code=error_codes.CANDIDATE_NOT_FOUND, message="候选不存在", status=404)
    if candidate.status != MemoryCandidate.Status.PENDING:
        raise AppError(code=error_codes.CONFLICT, message="候选已被处理", status=409)
    memory_settings.ensure_write_allowed(user)

    with transaction.atomic():
        entry, created = write_service.create_entry(
            user,
            text=candidate.text,
            category=candidate.category,
            keywords=candidate.keywords,
            importance=candidate.importance,
            confidence=candidate.confidence or 1.0,
            source_type=candidate.source_type,
            source_conversation=candidate.source_conversation,
            source_message=candidate.source_message,
            evidence=candidate.evidence,
        )
        candidate.status = MemoryCandidate.Status.CONFIRMED
        candidate.reviewed_at = timezone.now()
        candidate.metadata = {
            **(candidate.metadata or {}),
            "confirmed_entry_id": entry.id,
            "merged": not created,
        }
        candidate.save(update_fields=["status", "reviewed_at", "metadata", "updated_at"])
        log_action(
            user=user,
            action="candidate_confirmed",
            target_type="memory_candidate",
            target_id=candidate.id,
            details={"entry_id": entry.id, "merged": not created},
        )
    return entry, candidate


def reject_candidate(user, candidate: MemoryCandidate) -> MemoryCandidate:
    if candidate.user_id != user.id:
        raise AppError(code=error_codes.CANDIDATE_NOT_FOUND, message="候选不存在", status=404)
    if candidate.status != MemoryCandidate.Status.PENDING:
        raise AppError(code=error_codes.CONFLICT, message="候选已被处理", status=409)
    candidate.status = MemoryCandidate.Status.REJECTED
    candidate.reviewed_at = timezone.now()
    candidate.save(update_fields=["status", "reviewed_at", "updated_at"])
    log_action(
        user=user,
        action="candidate_rejected",
        target_type="memory_candidate",
        target_id=candidate.id,
    )
    return candidate


def update_candidate(user, candidate: MemoryCandidate, **fields) -> MemoryCandidate:
    if candidate.user_id != user.id:
        raise AppError(code=error_codes.CANDIDATE_NOT_FOUND, message="候选不存在", status=404)
    if candidate.status != MemoryCandidate.Status.PENDING:
        raise AppError(code=error_codes.CONFLICT, message="只能修改待确认候选", status=409)
    memory_settings.ensure_write_allowed(user)

    allowed = {"category", "text", "keywords", "importance", "evidence"}
    unknown = set(fields) - allowed
    if unknown:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="包含不允许修改的字段", status=400)

    if "category" in fields:
        fields["category"] = write_service._validate_category(fields["category"])
    if "text" in fields:
        fields["text"] = write_service._validate_text(fields["text"])
    if "importance" in fields:
        fields["importance"] = write_service._validate_importance(fields["importance"])
    if "evidence" in fields:
        fields["evidence"] = normalize_text(fields["evidence"])[:60]
    if "keywords" in fields:
        fields["keywords"] = write_service._normalize_keywords(
            fields["keywords"],
            fields.get("text", candidate.text),
            fields.get("category", candidate.category),
        )

    text = fields.get("text", candidate.text)
    evidence = fields.get("evidence", candidate.evidence)
    reason = refusal(f"{text}\n{evidence}")
    if reason:
        raise AppError(code=error_codes.MEMORY_SENSITIVE_REJECTED, message=reason, status=422)

    if "text" in fields:
        new_hash = text_hash(fields["text"])
        duplicate = MemoryCandidate.objects.filter(
            user=user,
            content_hash=new_hash,
            status=MemoryCandidate.Status.PENDING,
        ).exclude(pk=candidate.pk).first()
        if duplicate:
            raise AppError(
                code=error_codes.MEMORY_DUPLICATE,
                message="已有相同的待确认候选",
                status=409,
                details={"existing_candidate_id": duplicate.id},
            )
        fields["content_hash"] = new_hash

    for key, value in fields.items():
        setattr(candidate, key, value)
    candidate.save()
    return candidate


def list_candidates(user, *, status: str | None = None):
    queryset = MemoryCandidate.objects.filter(user=user)
    if status:
        queryset = queryset.filter(status=status)
    return queryset.order_by("-created_at")


def get_candidate(user, candidate_id: int) -> MemoryCandidate:
    candidate = MemoryCandidate.objects.filter(user=user, id=candidate_id).first()
    if candidate is None:
        raise AppError(code=error_codes.CANDIDATE_NOT_FOUND, message="候选不存在", status=404)
    return candidate
