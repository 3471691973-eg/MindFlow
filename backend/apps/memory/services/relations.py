"""Relation detection between a new candidate and existing long-term memories.

Actions:
  * ADD        — unrelated durable fact
  * SUPPLEMENT — adds detail to an existing fact without replacing it
  * UPDATE     — replaces an outdated fact (old entry becomes ``superseded``)
  * NOOP       — duplicate; nothing to do
  * CONFLICT   — contradicts an existing fact; park for the user
  * PENDING    — ambiguous; park for the user

The model may send ``relation_hint`` (add/update/supplement/conflict/pending),
but the hint is only a tiebreaker. Exact/near duplicates and explicit temporal
markers are decided deterministically.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apps.memory.models import MemoryEntry
from apps.memory.services.matching import normalize_for_match
from apps.memory.utils import extract_keywords, jaccard, text_hash

UPDATE_MARKERS = (
    "改为",
    "改成",
    "现在",
    "已经",
    "升级",
    "不再",
    "换成",
    "迁移到",
    "更新为",
    "调整为",
    "转向",
    "停止",
    "改用",
    "目前",
    "最新",
)
SUPPLEMENT_MARKERS = (
    "也",
    "还",
    "另外",
    "同时",
    "开始",
    "新增",
    "加入",
    "补充",
    "此外",
    "并且",
    "除了",
    "另外还",
)


@dataclass(frozen=True)
class RelationDecision:
    action: str
    target: MemoryEntry | None = None
    overlap: float = 0.0
    reason: str = ""

    @property
    def should_write(self) -> bool:
        return self.action in {"add", "supplement", "update"}


def _active_entries(user):
    now = timezone.now()
    return MemoryEntry.objects.filter(
        user=user,
        status=MemoryEntry.Status.ACTIVE,
        deleted_at__isnull=True,
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))


_ENTITY = re.compile(r"[a-z][a-z0-9_+#.\-]{1,}")
# Generic words are not enough to prove "same subject"; only specific
# product/technology names (OpenAI, Django, PostgreSQL…) may trigger an update.
GENERIC_ENTITIES = {"api", "ai", "ui", "db", "sql", "web", "app", "cli", "http", "https"}


def _text_terms(text: str, category: str) -> set[str]:
    return set(extract_keywords(text, category=category, limit=20))


def _entities(text: str) -> set[str]:
    """ASCII entities (product/technology/version names) are strong subject keys."""
    return {match for match in _ENTITY.findall((text or "").lower()) if len(match) >= 2}


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", normalize_for_match(text))


def _similarity(
    *,
    category: str,
    text: str,
    keywords,
    entry: MemoryEntry,
) -> float:
    """Blend keyword overlap with text overlap so shared explicit keywords count."""
    keyword_overlap = jaccard(set(keywords or []), set(entry.keywords or []))
    text_overlap = jaccard(
        _text_terms(text, category),
        _text_terms(entry.text, entry.category),
    )
    return max(keyword_overlap, text_overlap)


def _markers_present(text: str, markers) -> bool:
    return any(marker in text for marker in markers)


def classify(
    user,
    *,
    category: str,
    text: str,
    keywords=None,
    relation_hint: str | None = None,
    confidence: float = 0.0,
) -> RelationDecision:
    hint = (relation_hint or "").strip().lower()

    existing = _active_entries(user).filter(content_hash=text_hash(text)).first()
    if existing is not None:
        return RelationDecision("noop", existing, 1.0, "exact_duplicate")

    same_category = list(_active_entries(user).filter(category=category))
    new_compact = _compact(text)
    for entry in same_category:
        old_compact = _compact(entry.text)
        shorter, longer = sorted((new_compact, old_compact), key=len)
        if len(shorter) >= 8 and shorter in longer:
            # "用户长期使用 Django 和 PostgreSQL" vs "...进行后端开发"
            return RelationDecision("noop", entry, 1.0, "containment_duplicate")

    scored: list[tuple[float, MemoryEntry]] = []
    for entry in same_category:
        overlap = _similarity(
            category=category, text=text, keywords=keywords, entry=entry
        )
        if overlap > 0:
            scored.append((overlap, entry))
    scored.sort(key=lambda item: (-item[0], item[1].updated_at.timestamp(), item[1].id))

    near_threshold = settings.MEMORY_RELATION_NEAR_DUPLICATE
    supersede_threshold = settings.MEMORY_RELATION_SUPERSEDE

    best_overlap, best_entry = (scored[0] if scored else (0.0, None))

    if best_entry is not None and best_overlap >= settings.MEMORY_NEAR_DUPLICATE_THRESHOLD:
        # Very close wording for the same category is treated as the same fact.
        return RelationDecision("noop", best_entry, best_overlap, "near_duplicate")

    has_update = _markers_present(text, UPDATE_MARKERS)
    has_supplement = _markers_present(text, SUPPLEMENT_MARKERS)

    new_entities = _entities(text) | _entities(" ".join(str(k) for k in (keywords or [])))
    cross_category = hint in {"update", "conflict"} or has_update
    entity_pool = list(_active_entries(user)) if cross_category else same_category
    entity_matches = []
    if new_entities:
        for entry in entity_pool:
            entry_entities = _entities(entry.text) | _entities(
                " ".join(str(k) for k in (entry.keywords or []))
            )
            shared = (new_entities & entry_entities) - GENERIC_ENTITIES
            if shared:
                entity_matches.append((len(shared), entry))
    entity_matches.sort(key=lambda item: (-item[0], item[1].id))
    entity_target = entity_matches[0][1] if entity_matches else None

    if entity_target is not None and hint == "conflict":
        return RelationDecision("conflict", entity_target, 0.6, "entity_conflict")
    if entity_target is not None and (hint == "update" or has_update):
        # The model's update hint plus a shared entity (OpenAI/PostgreSQL/…)
        # is a reliable "same fact, new value" signal even when wording differs.
        return RelationDecision("update", entity_target, 0.6, "entity_update")

    if hint == "conflict":
        return RelationDecision("conflict", best_entry, best_overlap, "model_conflict")
    if hint == "pending":
        return RelationDecision("pending", best_entry, best_overlap, "model_pending")

    if best_entry is not None and best_overlap >= near_threshold:
        if hint == "update" and best_overlap >= supersede_threshold:
            return RelationDecision("update", best_entry, best_overlap, "hint_update")
        if has_update and best_overlap >= supersede_threshold:
            return RelationDecision("update", best_entry, best_overlap, "update_marker")
        if hint == "supplement" or has_supplement:
            return RelationDecision("supplement", best_entry, best_overlap, "supplement")
        if has_update and best_overlap >= near_threshold:
            # Same subject + temporal marker but weaker overlap: update is the
            # most useful interpretation, yet the user can still see history.
            return RelationDecision("update", best_entry, best_overlap, "weak_update_marker")

    if hint == "update":
        return RelationDecision("pending", best_entry, best_overlap, "hint_update_no_target")
    if hint == "supplement":
        return RelationDecision("add", None, best_overlap, "supplement_without_target")

    if confidence < settings.MEMORY_PENDING_THRESHOLD:
        return RelationDecision("add", None, best_overlap, "new_fact")

    return RelationDecision("add", None, best_overlap, "new_fact")
