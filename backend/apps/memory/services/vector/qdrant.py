"""Qdrant Server/HTTP adapter.

Local file mode is deliberately not used: it takes an exclusive file lock and
cannot serve multiple Django worker processes.
"""

from __future__ import annotations

import importlib.util
import logging

from django.conf import settings

from .base import VectorHit

logger = logging.getLogger(__name__)


def qdrant_available() -> bool:
    return importlib.util.find_spec("qdrant_client") is not None


class QdrantVectorStore:
    def __init__(
        self,
        *,
        url: str | None = None,
        api_key: str | None = None,
        collection: str | None = None,
        dims: int | None = None,
        timeout: int | None = None,
    ) -> None:
        self.url = url if url is not None else settings.MEMORY_QDRANT_URL
        self.api_key = api_key if api_key is not None else settings.MEMORY_QDRANT_API_KEY
        self.collection = collection or settings.MEMORY_QDRANT_COLLECTION
        self.dims = dims or settings.MEMORY_EMBEDDING_DIMS
        self.timeout = timeout or settings.MEMORY_QDRANT_TIMEOUT
        self._client = None
        self._ready = False

    @property
    def available(self) -> bool:
        return qdrant_available()

    def _get_client(self):
        if self._client is None:
            from qdrant_client import QdrantClient

            self._client = QdrantClient(
                url=self.url,
                api_key=self.api_key or None,
                timeout=self.timeout,
            )
        return self._client

    def ensure_collection(self) -> None:
        if self._ready:
            return
        from qdrant_client.models import Distance, VectorParams

        client = self._get_client()
        if not client.collection_exists(self.collection):
            client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(size=self.dims, distance=Distance.COSINE),
            )
        try:
            client.create_payload_index(
                collection_name=self.collection,
                field_name="user_id",
                field_schema="integer",
            )
        except Exception:  # noqa: BLE001 - index may already exist
            logger.debug("qdrant payload index already present")
        self._ready = True

    def upsert(self, *, point_id: str, vector: list[float], payload: dict) -> None:
        from qdrant_client.models import PointStruct

        self.ensure_collection()
        self._get_client().upsert(
            collection_name=self.collection,
            points=[PointStruct(id=point_id, vector=vector, payload=payload)],
        )

    def delete(self, point_id: str) -> None:
        if not self.available:
            return
        self.ensure_collection()
        try:
            from qdrant_client.models import PointIdsList

            selector = PointIdsList(points=[point_id])
        except Exception:  # noqa: BLE001
            selector = [point_id]
        self._get_client().delete(
            collection_name=self.collection,
            points_selector=selector,
        )

    def delete_user(self, user_id: int) -> None:
        if not self.available:
            return
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        self.ensure_collection()
        self._get_client().delete(
            collection_name=self.collection,
            points_selector=FilterSelector(
                filter=Filter(
                    must=[
                        FieldCondition(key="user_id", match=MatchValue(value=int(user_id)))
                    ]
                )
            ),
        )

    def exists(self, point_id: str) -> bool:
        if not self.available:
            return False
        self.ensure_collection()
        try:
            records = self._get_client().retrieve(
                collection_name=self.collection,
                ids=[point_id],
                with_payload=False,
                with_vectors=False,
            )
        except Exception:  # noqa: BLE001 - treat unreachable as missing
            return False
        return bool(records)

    def search(
        self, *, vector: list[float], user_id: int, top_k: int
    ) -> list[VectorHit]:
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        self.ensure_collection()
        query_filter = Filter(
            must=[FieldCondition(key="user_id", match=MatchValue(value=int(user_id)))]
        )
        client = self._get_client()
        try:
            hits = client.search(
                collection_name=self.collection,
                query_vector=vector,
                query_filter=query_filter,
                limit=top_k,
                with_payload=True,
            )
        except AttributeError:
            result = client.query_points(
                collection_name=self.collection,
                query=vector,
                query_filter=query_filter,
                limit=top_k,
                with_payload=True,
            )
            hits = result.points

        results: list[VectorHit] = []
        for hit in hits:
            payload = getattr(hit, "payload", None) or {}
            results.append(
                VectorHit(
                    point_id=str(hit.id),
                    entry_id=payload.get("entry_id"),
                    score=float(getattr(hit, "score", 0.0) or 0.0),
                    payload=payload,
                )
            )
        return results
