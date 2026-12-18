from __future__ import annotations

from apps.ai.llm.base import LLMResponse


class FakeEmbedder:
    """Deterministic embeddings for tests; no network, no model."""

    def __init__(self, dims: int = 8):
        self.dims = dims
        self.calls: list[str] = []

    def _vec(self, text: str) -> list[float]:
        seed = sum(ord(ch) for ch in text) or 1
        return [((seed + i) % 17) / 17.0 for i in range(self.dims)]

    def embed_one(self, text: str) -> list[float]:
        self.calls.append(text)
        return self._vec(text)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_one(text) for text in texts]


class FakeVectorStore:
    """In-memory Qdrant stand-in that enforces user_id filtering."""

    available = True

    def __init__(self, *, score: float = 0.9, fail_search: bool = False):
        self.points: dict[str, dict] = {}
        self.deleted: list[str] = []
        self.upserts: list[str] = []
        self.score = score
        self.fail_search = fail_search

    def ensure_collection(self) -> None:
        return None

    def upsert(self, *, point_id: str, vector: list[float], payload: dict) -> None:
        self.points[point_id] = {"vector": vector, "payload": payload}
        self.upserts.append(point_id)

    def delete(self, point_id: str) -> None:
        self.points.pop(point_id, None)
        self.deleted.append(point_id)

    def delete_user(self, user_id: int) -> None:
        for point_id, point in list(self.points.items()):
            if point["payload"].get("user_id") == user_id:
                self.points.pop(point_id, None)

    def exists(self, point_id: str) -> bool:
        return point_id in self.points

    def search(self, *, vector, user_id: int, top_k: int):
        from apps.memory.services.vector.base import VectorHit

        if self.fail_search:
            raise RuntimeError("vector down")
        hits = []
        for point_id, point in self.points.items():
            payload = point["payload"]
            if payload.get("user_id") != user_id:
                continue
            hits.append(
                VectorHit(
                    point_id=point_id,
                    entry_id=payload.get("entry_id"),
                    score=self.score,
                    payload=payload,
                )
            )
        return hits[:top_k]


class FakeLLMClient:
    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.calls = []

    def chat(self, messages, *, temperature=None, max_tokens=None, json_mode=False):
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "json_mode": json_mode,
            }
        )
        if self.error:
            raise self.error
        content = self.responses.pop(0) if self.responses else "这是一条测试回复。"
        return LLMResponse(
            content=content,
            model="fake-model",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
        )
