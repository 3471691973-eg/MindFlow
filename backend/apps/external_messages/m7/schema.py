"""Strict validation of untrusted model output (no Pydantic dependency).

The model returns JSON text; nothing is persisted before passing through this
module. Invalid items are dropped and counted; invalid top-level output raises
``LLMOutputInvalid`` so the worker can retry with backoff.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from django.conf import settings

from apps.ai.llm.base import LLMOutputInvalid

from .timeparse import normalize_precision, normalize_time_value

EVENT_TYPES = {
    "deadline",
    "notification",
    "decision",
    "progress",
    "risk",
    "problem",
    "requirement",
    "discussion",
    "commitment",
    "cancellation",
    "update",
    "event",
    "conflict",
}
PRIORITIES = {"low", "medium", "high"}
ASSIGNEE_TYPES = {"current_user", "other", "unassigned"}
TASK_ACTIONS = {"create", "update", "complete", "cancel"}
MEMORY_CATEGORIES = {
    "identity",
    "study",
    "goals",
    "preference",
    "people",
    "constraint",
    "stack",
    "project",
}


@dataclass
class ValidatedOutput:
    schema_version: str
    summary: dict | None = None
    events: list[dict] = field(default_factory=list)
    tasks: list[dict] = field(default_factory=list)
    risks: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    progress_updates: list[dict] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    notifications: list[dict] = field(default_factory=list)
    memory_candidates: list[dict] = field(default_factory=list)
    dropped: list[dict] = field(default_factory=list)
    dropped_evidence_ids: list[int] = field(default_factory=list)


def extract_json(raw: str) -> dict:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        value = json.loads(text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise LLMOutputInvalid(f"分析输出不是合法 JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise LLMOutputInvalid("分析输出必须是 JSON 对象")
    return value


def _clean_text(value, *, max_len: int) -> str:
    text = str(value or "").strip()
    # Strip control characters except newlines/tabs; keep original wording.
    text = "".join(ch for ch in text if ch in "\n\t" or ord(ch) >= 32)
    return text[:max_len]


def _clamp(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if number != number:  # NaN
        return 0.0
    return max(0.0, min(1.0, number))


def _validate_evidence(raw_ids, allowed_messages: dict[int, object], dropped_ids: list[int]) -> list[int]:
    if not isinstance(raw_ids, list):
        return []
    result: list[int] = []
    for raw in raw_ids:
        try:
            message_id = int(raw)
        except (TypeError, ValueError):
            continue
        if message_id in result:
            continue
        if message_id in allowed_messages:
            result.append(message_id)
        else:
            dropped_ids.append(message_id)
    return result


def _validate_time_fields(item: dict, *, due: bool = False) -> tuple[str, object, str, bool]:
    expr_key = "due_expression" if due else "time_expression"
    norm_key = "normalized_due_time" if due else "normalized_time"
    expression = _clean_text(item.get(expr_key), max_len=200)
    normalized, valid = normalize_time_value(item.get(norm_key))
    if not valid:
        return expression, None, "unknown", False
    precision = normalize_precision(
        item.get("time_precision"), expression=expression, normalized=normalized
    )
    return expression, normalized, precision, True


def _validate_task(raw, allowed_messages, dropped_ids) -> dict | None:
    if not isinstance(raw, dict):
        return None
    title = _clean_text(raw.get("title"), max_len=200)
    if not title:
        return None
    evidence_ids = _validate_evidence(
        raw.get("evidence_message_ids") or raw.get("message_ids"),
        allowed_messages,
        dropped_ids,
    )
    if not evidence_ids:
        return None

    assignee_raw = raw.get("assignee") if isinstance(raw.get("assignee"), dict) else {}
    assignee_type = str(assignee_raw.get("type", raw.get("assignee_type", "unassigned"))).strip().lower()
    if assignee_type not in ASSIGNEE_TYPES:
        assignee_type = "unassigned"
    assignee_name = _clean_text(
        assignee_raw.get("name", raw.get("assignee_name")), max_len=200
    ) or None
    if assignee_type == "other" and not assignee_name:
        assignee_type = "unassigned"
    if assignee_type != "other":
        assignee_name = None

    due_expression, normalized_due, due_precision, time_valid = _validate_time_fields(
        raw, due=True
    )
    if not time_valid:
        return None
    priority = str(raw.get("priority", "medium")).strip().lower()
    if priority not in PRIORITIES:
        priority = "medium"
    action = str(raw.get("action", "create")).strip().lower()
    if action not in TASK_ACTIONS:
        action = "create"
    related_task_id = raw.get("related_task_id")
    try:
        related_task_id = int(related_task_id) if related_task_id is not None else None
    except (TypeError, ValueError):
        related_task_id = None

    return {
        "title": title,
        "description": _clean_text(raw.get("description") or raw.get("content"), max_len=4000),
        "reason": _clean_text(raw.get("reason"), max_len=300),
        "assignee_type": assignee_type,
        "assignee_name": assignee_name,
        "due_expression": due_expression,
        "normalized_due_at": normalized_due,
        "due_precision": due_precision,
        "priority": priority,
        "action": action,
        "related_task_id": related_task_id,
        "project_name": _clean_text(raw.get("project_name"), max_len=200) or None,
        "evidence_ids": evidence_ids,
        "confidence": _clamp(raw.get("confidence", 0.0)),
        "requires_confirmation": True,
    }


def _validate_generic(raw, allowed_messages, dropped_ids, *, default_kind=None) -> dict | None:
    if not isinstance(raw, dict):
        return None
    title = _clean_text(raw.get("title") or raw.get("description"), max_len=200)
    description = _clean_text(raw.get("description") or raw.get("content"), max_len=4000)
    if not (title or description):
        return None
    if not title:
        title = description[:80]
    if not description:
        description = title
    kind = str(raw.get("type") or default_kind or "event").strip().lower()
    if kind not in EVENT_TYPES:
        kind = default_kind or "event"
    evidence_ids = _validate_evidence(
        raw.get("evidence_message_ids") or raw.get("message_ids"),
        allowed_messages,
        dropped_ids,
    )
    if not evidence_ids:
        return None
    time_expression, normalized_at, time_precision, time_valid = _validate_time_fields(raw)
    if not time_valid:
        return None
    severity = str(raw.get("severity", "")).strip().lower()
    if severity not in {"low", "medium", "high"}:
        severity = ""
    return {
        "kind": kind,
        "title": title,
        "description": description,
        "reason": _clean_text(raw.get("reason"), max_len=300),
        "severity": severity,
        "time_expression": time_expression,
        "normalized_at": normalized_at,
        "time_precision": time_precision,
        "evidence_ids": evidence_ids,
        "confidence": _clamp(raw.get("confidence", 0.0)),
    }


def _validate_memory(raw, allowed_messages, dropped_ids) -> dict | None:
    if not isinstance(raw, dict):
        return None
    text = _clean_text(raw.get("text"), max_len=500)
    if not text:
        return None
    category = str(raw.get("category", "project")).strip().lower()
    if category not in MEMORY_CATEGORIES:
        return None
    evidence_ids = _validate_evidence(
        raw.get("evidence_message_ids") or raw.get("message_ids"),
        allowed_messages,
        dropped_ids,
    )
    if not evidence_ids:
        return None
    try:
        importance = int(raw.get("importance", 5))
    except (TypeError, ValueError):
        importance = 5
    importance = min(10, max(1, importance))
    return {
        "text": text,
        "category": category,
        "importance": importance,
        "evidence_ids": evidence_ids,
        "confidence": _clamp(raw.get("confidence", 0.0)),
    }


def validate_analysis_output(
    data: dict,
    *,
    allowed_messages: dict[int, object],
) -> ValidatedOutput:
    """Validate a parsed model JSON object. Raises LLMOutputInvalid only for
    structurally unusable top-level output."""
    if not isinstance(data, dict):
        raise LLMOutputInvalid("分析输出必须是 JSON 对象")
    schema_version = str(data.get("schema_version") or "").strip()
    if schema_version and schema_version != settings.M7_ANALYSIS_SCHEMA_VERSION:
        raise LLMOutputInvalid(f"不支持的 schema_version: {schema_version}")

    output = ValidatedOutput(
        schema_version=schema_version or settings.M7_ANALYSIS_SCHEMA_VERSION
    )
    max_items = settings.M7_ANALYSIS_MAX_ITEMS

    raw_summary = data.get("conversation_summary")
    if isinstance(raw_summary, dict):
        content = _clean_text(raw_summary.get("content"), max_len=2000)
        evidence_ids = _validate_evidence(
            raw_summary.get("evidence_message_ids")
            or raw_summary.get("message_ids"),
            allowed_messages,
            output.dropped_evidence_ids,
        )
        if content and evidence_ids:
            output.summary = {"content": content, "evidence_ids": evidence_ids}

    sections = [
        ("events", output.events, None),
        ("risks", output.risks, "risk"),
        ("decisions", output.decisions, "decision"),
        ("progress_updates", output.progress_updates, "progress"),
        ("conflicts", output.conflicts, "conflict"),
        ("notifications", output.notifications, "notification"),
    ]
    total_items = 0
    for key, target, default_kind in sections:
        raw_list = data.get(key, [])
        if not isinstance(raw_list, list):
            output.dropped.append({"section": key, "reason": "not_a_list"})
            continue
        for raw in raw_list:
            if total_items >= max_items:
                output.dropped.append({"section": key, "reason": "max_items"})
                break
            item = _validate_generic(
                raw,
                allowed_messages,
                output.dropped_evidence_ids,
                default_kind=default_kind,
            )
            if item is None:
                output.dropped.append({"section": key, "reason": "invalid_item"})
                continue
            target.append(item)
            total_items += 1

    raw_tasks = data.get("tasks", [])
    if isinstance(raw_tasks, list):
        for raw in raw_tasks[:max_items]:
            item = _validate_task(raw, allowed_messages, output.dropped_evidence_ids)
            if item is None:
                output.dropped.append({"section": "tasks", "reason": "invalid_item"})
                continue
            output.tasks.append(item)
    elif raw_tasks is not None:
        output.dropped.append({"section": "tasks", "reason": "not_a_list"})

    raw_memories = data.get("memory_candidates", [])
    if isinstance(raw_memories, list):
        for raw in raw_memories[:max_items]:
            item = _validate_memory(raw, allowed_messages, output.dropped_evidence_ids)
            if item is None:
                output.dropped.append({"section": "memory_candidates", "reason": "invalid_item"})
                continue
            output.memory_candidates.append(item)

    has_any = bool(
        output.summary
        or output.events
        or output.tasks
        or output.risks
        or output.decisions
        or output.progress_updates
        or output.conflicts
        or output.notifications
        or output.memory_candidates
    )
    declared_items = any(
        isinstance(data.get(key), list) and len(data.get(key)) > 0
        for key in (
            "events",
            "tasks",
            "risks",
            "decisions",
            "progress_updates",
            "conflicts",
            "notifications",
            "memory_candidates",
        )
    )
    if not has_any and declared_items:
        raise LLMOutputInvalid("分析输出的全部条目均未通过校验")
    return output
