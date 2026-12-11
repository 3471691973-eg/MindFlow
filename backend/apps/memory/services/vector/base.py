from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class VectorHit:
    point_id: str
    entry_id: int | None
    score: float
    payload: dict = field(default_factory=dict)


class VectorStore(Protocol):
    available: bool

    def ensure_collection(self) -> None: ...

    def upsert(self, *, point_id: str, vector: list[float], payload: dict) -> None: ...

    def delete(self, point_id: str) -> None: ...

    def delete_user(self, user_id: int) -> None: ...

    def exists(self, point_id: str) -> bool: ...

    def search(
        self, *, vector: list[float], user_id: int, top_k: int
    ) -> list[VectorHit]: ...
