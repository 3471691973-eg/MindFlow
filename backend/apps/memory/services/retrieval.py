from __future__ import annotations

from django.conf import settings
from django.utils import timezone

from apps.memory.services.matching import (
    filter_muted,
    get_never_mention_topics,
)
from apps.memory.services.settings import memory_off
from apps.memory.services.summary import active_entries
from apps.memory.utils import query_terms


def retrieve(user, query: str, *, limit: int | None = None) -> list:
    """Keyword/bigram retrieval over active entries.

    This deliberately avoids a vector database in M1. Callers must treat a
    memory-service failure as non-fatal for chat.
    """
    if memory_off(user):
        return []
    top_k = limit or settings.MEMORY_RETRIEVAL_TOP_K
    terms = set(query_terms(query))
    now = timezone.now()
    scored = []
    topics = get_never_mention_topics(user)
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
    return [entry for _, entry in scored[:top_k]]
