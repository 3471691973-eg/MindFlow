"""Vector retrieval adapters and test seams.

PostgreSQL remains the source of truth; this package only stores derived
embeddings. ``get_store`` returns a Noop store when the feature is disabled or
Qdrant is not importable, so callers can stay branch-free.
"""

from __future__ import annotations

import time
import uuid

from django.conf import settings

from .base import VectorHit
from .noop import NoopVectorStore

_NAMESPACE = uuid.UUID("6f1d0c1a-6b3f-5a6e-9f3a-2f1c9b8e7a10")

_overrides: dict = {"store": None, "embedder": None}
_store_singleton = None
_cooldown_until = 0.0


def stable_point_id(entry_id: int) -> str:
    return str(uuid.uuid5(_NAMESPACE, f"memory:{entry_id}"))


def vector_enabled() -> bool:
    return bool(settings.MEMORY_VECTOR_ENABLED)


def set_overrides(*, store=None, embedder=None) -> None:
    """Test seam: inject fake stores/embedders."""
    _overrides["store"] = store
    _overrides["embedder"] = embedder


def reset_overrides() -> None:
    _overrides["store"] = None
    _overrides["embedder"] = None
    global _store_singleton, _cooldown_until
    _store_singleton = None
    _cooldown_until = 0.0


def mark_unavailable(seconds: int | None = None) -> None:
    """Open the circuit briefly so chat is not stalled by a dead vector stack."""
    global _cooldown_until
    cooldown = seconds if seconds is not None else settings.MEMORY_VECTOR_FAILURE_COOLDOWN_SECONDS
    _cooldown_until = time.time() + max(0, cooldown)


def get_store():
    if _overrides["store"] is not None:
        return _overrides["store"]
    if not vector_enabled():
        return NoopVectorStore()
    if time.time() < _cooldown_until:
        return NoopVectorStore()
    global _store_singleton
    if _store_singleton is None:
        from .qdrant import QdrantVectorStore, qdrant_available

        if not qdrant_available():
            _store_singleton = NoopVectorStore()
        else:
            _store_singleton = QdrantVectorStore()
    return _store_singleton


def get_embedder():
    if _overrides["embedder"] is not None:
        return _overrides["embedder"]
    if not vector_enabled():
        return None
    from .embeddings import EmbeddingClient

    return EmbeddingClient(
        url=settings.MEMORY_EMBEDDING_URL,
        model=settings.MEMORY_EMBEDDING_MODEL,
        timeout=settings.MEMORY_EMBEDDING_TIMEOUT,
        dims=settings.MEMORY_EMBEDDING_DIMS,
        batch_size=settings.MEMORY_EMBEDDING_BATCH_SIZE,
    )


def mark_entry_dirty(entry, *, force: bool = False) -> None:
    from .sync import mark_entry_dirty as _mark

    _mark(entry, force=force)


__all__ = [
    "VectorHit",
    "NoopVectorStore",
    "stable_point_id",
    "vector_enabled",
    "set_overrides",
    "reset_overrides",
    "mark_unavailable",
    "get_store",
    "get_embedder",
    "mark_entry_dirty",
]
