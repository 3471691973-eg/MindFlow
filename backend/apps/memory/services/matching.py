"""Deterministic never-mention matching used by Profile and retrieval."""

from __future__ import annotations

import re
import unicodedata

from apps.memory.models import MemoryNeverMention


def normalize_for_match(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").casefold()
    return re.sub(r"\s+", " ", normalized).strip()


def _contains_cjk(text: str) -> bool:
    return any("一" <= char <= "鿿" for char in text)


def topic_matches(topic: str, *, text: str, keywords: list[str]) -> bool:
    normalized_topic = normalize_for_match(topic)
    if len(normalized_topic) < 2:
        return False

    haystacks = [normalize_for_match(text)]
    haystacks.extend(normalize_for_match(keyword) for keyword in (keywords or []))

    if _contains_cjk(normalized_topic):
        compact_topic = re.sub(r"\s+", "", normalized_topic)
        return any(
            compact_topic in re.sub(r"\s+", "", haystack) for haystack in haystacks
        )

    pattern = rf"(?<![a-z0-9]){re.escape(normalized_topic)}(?![a-z0-9])"
    return any(re.search(pattern, haystack) is not None for haystack in haystacks)


def get_never_mention_topics(user) -> list[str]:
    return list(
        MemoryNeverMention.objects.filter(user=user)
        .order_by("created_at")
        .values_list("topic", flat=True)
    )


def is_entry_muted(entry, topics: list[str]) -> bool:
    return any(
        topic_matches(topic, text=entry.text, keywords=entry.keywords or [])
        for topic in topics
    )


def filter_muted(entries, topics: list[str]):
    return [entry for entry in entries if not is_entry_muted(entry, topics)]
