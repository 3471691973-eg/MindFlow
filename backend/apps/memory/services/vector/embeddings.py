"""HTTP client for a local OpenAI-compatible embedding service.

The service is expected to expose ``POST {url}/embeddings`` and return
``{"data": [{"embedding": [...]}, ...]}``. MindFlow ships a local
BGE-small-zh-v1.5 (512-dim) ONNX server under ``backend/tools/embed_server``;
no user memory text is ever sent to a third-party embedding API.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)


class EmbeddingError(Exception):
    """Raised on transport or payload errors; callers fall back to keywords."""


class EmbeddingClient:
    def __init__(
        self,
        *,
        url: str,
        model: str = "bge-small-zh-v1.5",
        timeout: int = 10,
        dims: int = 512,
        batch_size: int = 16,
    ) -> None:
        self.url = (url or "").rstrip("/")
        self.model = model
        self.timeout = timeout
        self.dims = dims
        self.batch_size = max(1, batch_size)

    def _endpoint(self) -> str:
        if not self.url:
            raise EmbeddingError("embedding url is not configured")
        if self.url.endswith("/embeddings"):
            return self.url
        return f"{self.url}/embeddings"

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            vectors.extend(self._embed_batch(batch))
        return vectors

    def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        payload = json.dumps({"model": self.model, "input": batch}).encode("utf-8")
        request = urllib.request.Request(
            self._endpoint(),
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise EmbeddingError(f"embedding request failed: {exc.__class__.__name__}") from exc

        try:
            data = json.loads(body)
            rows = data["data"]
            vectors = [row["embedding"] for row in rows]
        except (ValueError, KeyError, TypeError) as exc:
            raise EmbeddingError("embedding response is invalid") from exc

        if len(vectors) != len(batch):
            raise EmbeddingError("embedding response size mismatch")
        if self.dims and any(len(vector) != self.dims for vector in vectors):
            raise EmbeddingError(
                f"embedding dimension mismatch (expected {self.dims})"
            )
        return vectors

    def embed_one(self, text: str) -> list[float]:
        vectors = self.embed([text])
        if not vectors:
            raise EmbeddingError("empty embedding")
        return vectors[0]
