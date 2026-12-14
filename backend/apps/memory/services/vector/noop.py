from __future__ import annotations

from .base import VectorHit


class NoopVectorStore:
    """Used when vector retrieval is disabled or Qdrant is unreachable."""

    available = False

    def ensure_collection(self) -> None:
        return None

    def upsert(self, *, point_id: str, vector: list[float], payload: dict) -> None:
        return None

    def delete(self, point_id: str) -> None:
        return None

    def delete_user(self, user_id: int) -> None:
        return None

    def exists(self, point_id: str) -> bool:
        return False

    def search(
        self, *, vector: list[float], user_id: int, top_k: int
    ) -> list[VectorHit]:
        return []
