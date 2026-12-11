"""Hybrid retrieval: PostgreSQL keyword/bigram + optional vector recall.

Vector hits are always re-verified against PostgreSQL (current user, active,
not expired, not deleted, not never_mention) before they can be injected. If the
vector layer is disabled, unavailable, or errors, keyword retrieval still works.
"""

from __future__ import annotations

import logging
from collections import defaultdict

from django.conf import settings
from django.utils import timezone

from apps.memory.models import MemoryEntry
from apps.memory.services.matching import (
    filter_muted,
    get_never_mention_topics,
)
from apps.memory.services.settings import effective, memory_off
from apps.memory.services.summary import active_entries, context_entries
from apps.memory.services.vector import (
    get_embedder,
    get_store,
    mark_unavailable,
    vector_enabled,
)
from apps.memory.utils import query_terms

logger = logging.getLogger(__name__)


def _keyword_ranked(user, query: str, *, topics, candidates: int):
    terms = set(query_terms(query))
    now = timezone.now()
    scored = []
    for entry in filter_muted(active_entries(user), topics):
        entry_terms = set(entry.keywords or [])
        entry_terms.update(query_terms(entry.text))
        overlap = len(terms & entry_terms)
        if terms and overlap == 0:
            continue
        importance = entry.importance / 10
        age_days = max(0.0, (now - entry.updated_at).total_seconds() / 86400)
        recency = max(0.0, 1.0 - age_days / 365)
        score = (
            (overlap / max(1, len(terms))) * 0.6
            + importance * 0.3
            + recency * 0.1
        )
        scored.append((score, entry))
    scored.sort(key=lambda item: (-item[0], -item[1].importance, -item[1].updated_at.timestamp()))
    return scored[:candidates]


def _vector_ranked(user, query: str, *, store, embedder, candidates: int):
    vector = embedder.embed_one(query)
    hits = store.search(vector=vector, user_id=int(user.id), top_k=candidates)
    entry_ids = [hit.entry_id for hit in hits if hit.entry_id]
    if not entry_ids:
        return []
    # Re-verify every hit against PostgreSQL's current state.
    allowed = {entry.id: entry for entry in context_entries(user)}
    entries = {
        entry_id: allowed[entry_id]
        for entry_id in entry_ids
        if entry_id in allowed
    }
    if not hits:
        return []
    hits = sorted(hits, key=lambda hit: -hit.score)
    threshold = max(
        settings.MEMORY_VECTOR_MIN_SCORE,
        hits[0].score - settings.MEMORY_VECTOR_RELATIVE_MARGIN,
    )
    ranked = []
    for hit in hits:
        if hit.score < threshold:
            continue
        entry = entries.get(hit.entry_id)
        if entry is None:
            continue
        ranked.append((hit.score, entry))
    return ranked


def retrieve_scored(
    user,
    query: str,
    *,
    limit: int | None = None,
    store=None,
    embedder=None,
) -> list[tuple[MemoryEntry, float]]:
    if memory_off(user):
        return []

    eff = effective(user)
    top_k = limit or eff.retrieval_top_k
    candidates = max(top_k, settings.MEMORY_RETRIEVAL_CANDIDATES)

    topics = get_never_mention_topics(user)
    keyword_ranked = _keyword_ranked(user, query, topics=topics, candidates=candidates)

    vector_ranked = []
    if vector_enabled():
        try:
            vector_ranked = _vector_ranked(
                user,
                query,
                store=store or get_store(),
                embedder=embedder or get_embedder(),
                candidates=candidates,
            )
        except Exception as exc:  # noqa: BLE001 - vector must never break chat
            logger.warning("memory_vector_retrieval_failed: %s", exc.__class__.__name__)
            mark_unavailable()
            vector_ranked = []

    if not vector_ranked:
        return [(entry, score) for score, entry in keyword_ranked[:top_k]]

    # Reciprocal Rank Fusion. Both lists are already relevance-ordered.
    k = settings.MEMORY_RRF_K
    fused: dict[int, float] = defaultdict(float)
    entries: dict[int, MemoryEntry] = {}
    for rank, (_score, entry) in enumerate(keyword_ranked, start=1):
        fused[entry.id] += 1.0 / (k + rank)
        entries[entry.id] = entry
    for rank, (_score, entry) in enumerate(vector_ranked, start=1):
        fused[entry.id] += 1.0 / (k + rank)
        entries[entry.id] = entry

    now = timezone.now()

    def final_score(entry: MemoryEntry):
        age_days = max(0.0, (now - entry.updated_at).total_seconds() / 86400)
        recency = max(0.0, 1.0 - age_days / 365)
        return fused[entry.id] + entry.importance * 0.001 + recency * 0.0005

    ordered = sorted(
        entries.values(), key=lambda e: (-final_score(e), -e.importance, e.id)
    )[:top_k]
    return [(entry, final_score(entry)) for entry in ordered]


def retrieve(
    user,
    query: str,
    *,
    limit: int | None = None,
    store=None,
    embedder=None,
) -> list[MemoryEntry]:
    return [
        entry
        for entry, _score in retrieve_scored(
            user, query, limit=limit, store=store, embedder=embedder
        )
    ]


__all__ = ["retrieve", "retrieve_scored", "get_never_mention_topics"]
