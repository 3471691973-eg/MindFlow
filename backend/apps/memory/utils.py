from __future__ import annotations

import hashlib
import re
import unicodedata

_CJK_RUN = re.compile(r"[一-鿿]{2,}")
_ASCII_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_+#.-]{1,}")


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    return re.sub(r"\s+", " ", normalized).strip()


def text_hash(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def extract_keywords(text: str, *, category: str | None = None, limit: int = 5) -> list[str]:
    """Derive 2-5 simple keywords/bigrams without an external tokenizer."""
    normalized = normalize_text(text)
    terms: list[str] = []
    for word in _ASCII_WORD.findall(normalized):
        terms.append(word.lower())
    for run in _CJK_RUN.findall(normalized):
        terms.append(run)
        if len(run) >= 2:
            terms.extend(run[i : i + 2] for i in range(len(run) - 1))

    deduped: list[str] = []
    for term in terms:
        term = term.strip().lower()
        if term and term not in deduped and len(term) <= 50:
            deduped.append(term)
        if len(deduped) >= limit:
            break

    if len(deduped) < 2:
        fallback = [normalized[:20] or "记忆", category or "其他"]
        for term in fallback:
            if term not in deduped:
                deduped.append(term)
    return deduped[:limit]


def query_terms(text: str, limit: int = 30) -> list[str]:
    normalized = normalize_text(text)
    terms = [w.lower() for w in _ASCII_WORD.findall(normalized)]
    for run in _CJK_RUN.findall(normalized):
        terms.append(run)
        terms.extend(run[i : i + 2] for i in range(len(run) - 1))
    deduped: list[str] = []
    for term in terms:
        term = term.strip().lower()
        if term and term not in deduped:
            deduped.append(term)
        if len(deduped) >= limit:
            break
    return deduped


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)
