import pytest
from django.test import override_settings

from apps.memory.models import MemoryEntry, MemoryVectorDoc
from apps.memory.services import write as write_service
from apps.memory.services.purge import purge_user_data
from apps.memory.services.retrieval import retrieve
from apps.memory.services.vector import set_overrides
from apps.memory.services.vector.reconcile import rebuild_user, reconcile
from apps.memory.services.vector.sync import sync_once

from .fakes import FakeEmbedder, FakeVectorStore


@pytest.fixture
def store():
    return FakeVectorStore()


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def vector_on(store, embedder):
    with override_settings(MEMORY_VECTOR_ENABLED=True):
        set_overrides(store=store, embedder=embedder)
        yield


def make_entry(user, text="用户喜欢喝咖啡", category="preference", **kwargs):
    entry, _ = write_service.create_entry(
        user, text=text, category=category, **kwargs
    )
    return entry


@pytest.mark.django_db
def test_entry_creates_outbox_and_syncs(vector_on, user, store, embedder):
    entry = make_entry(user)
    doc = MemoryVectorDoc.objects.get(entry=entry)
    assert doc.status == MemoryVectorDoc.Status.PENDING

    stats = sync_once(store=store, embedder=embedder)
    assert stats["synced"] == 1
    doc.refresh_from_db()
    assert doc.status == MemoryVectorDoc.Status.SYNCED
    assert store.points[doc.point_id]["payload"]["user_id"] == user.id
    assert store.points[doc.point_id]["payload"]["entry_id"] == entry.id

    # No pending rows -> no duplicate embedding work.
    embedder.calls.clear()
    assert sync_once(store=store, embedder=embedder)["claimed"] == 0
    assert embedder.calls == []


@pytest.mark.django_db
def test_update_overwrites_vector_and_skips_unchanged_hash(vector_on, user, store, embedder):
    entry = make_entry(user)
    sync_once(store=store, embedder=embedder)
    doc = MemoryVectorDoc.objects.get(entry=entry)
    point_id = doc.point_id
    old_hash = doc.content_hash

    # Importance-only update keeps the same content hash -> no resync.
    write_service.update_entry(user, entry, importance=9)
    doc.refresh_from_db()
    assert doc.status == MemoryVectorDoc.Status.SYNCED
    assert doc.content_hash == old_hash

    write_service.update_entry(user, entry, text="用户喜欢喝绿茶")
    doc.refresh_from_db()
    assert doc.status == MemoryVectorDoc.Status.PENDING
    sync_once(store=store, embedder=embedder)
    doc.refresh_from_db()
    assert doc.point_id == point_id
    assert store.points[point_id]["payload"]["content_hash"] == entry.content_hash
    assert doc.content_hash != old_hash


@pytest.mark.django_db
def test_archive_and_delete_remove_vector(vector_on, user, store, embedder):
    entry = make_entry(user)
    sync_once(store=store, embedder=embedder)
    point_id = MemoryVectorDoc.objects.get(entry=entry).point_id
    assert point_id in store.points

    write_service.archive_entry(user, entry)
    doc = MemoryVectorDoc.objects.get(entry=entry)
    assert doc.status == MemoryVectorDoc.Status.DELETE_PENDING
    sync_once(store=store, embedder=embedder)
    doc.refresh_from_db()
    assert doc.status == MemoryVectorDoc.Status.DELETED
    assert point_id not in store.points


@pytest.mark.django_db
def test_vector_search_is_scoped_to_user(vector_on, user, other_user, store, embedder):
    alice_entry = make_entry(user, text="用户喜欢喝咖啡")
    bob_entry = make_entry(other_user, text="用户喜欢喝咖啡")
    sync_once(store=store, embedder=embedder)

    alice_ids = {entry.id for entry in retrieve(user, "咖啡")}
    bob_ids = {entry.id for entry in retrieve(other_user, "咖啡")}
    assert alice_entry.id in alice_ids
    assert bob_entry.id not in alice_ids
    assert bob_entry.id in bob_ids
    assert alice_entry.id not in bob_ids


@pytest.mark.django_db
def test_vector_hit_is_reverified_against_postgres(vector_on, user, store, embedder):
    entry = make_entry(user, text="用户喜欢喝咖啡")
    sync_once(store=store, embedder=embedder)

    write_service.archive_entry(user, entry)
    # The vector point still exists until the sync worker runs, but PostgreSQL
    # says the entry is archived, so it must not be recalled.
    assert store.points
    assert retrieve(user, "咖啡") == []


@pytest.mark.django_db
def test_logical_delete_is_not_recalled_before_vector_sync(vector_on, user, store, embedder):
    entry = make_entry(user, text="用户喜欢喝咖啡")
    sync_once(store=store, embedder=embedder)
    write_service.soft_delete_entry(user, entry)
    # The point remains until the sync worker deletes it, but PostgreSQL must
    # already exclude the entry from retrieval.
    assert store.points
    assert retrieve(user, "咖啡") == []
    sync_once(store=store, embedder=embedder)
    assert not store.points


@pytest.mark.django_db
def test_never_mention_is_not_recalled_even_if_vector_has_it(vector_on, user, store, embedder):
    entry = make_entry(user, text="用户喜欢喝咖啡")
    sync_once(store=store, embedder=embedder)
    write_service.set_never_mention(user, entry, True)
    assert store.points
    assert retrieve(user, "咖啡") == []


@pytest.mark.django_db
def test_vector_failure_falls_back_to_keywords(vector_on, user, store, embedder):
    make_entry(user, text="用户喜欢喝咖啡")
    store.fail_search = True
    results = retrieve(user, "咖啡")
    assert any(entry.text == "用户喜欢喝咖啡" for entry in results)


@pytest.mark.django_db
def test_reconcile_repairs_missing_and_stale_docs(vector_on, user, store, embedder):
    entry = make_entry(user, text="用户喜欢喝咖啡")
    sync_once(store=store, embedder=embedder)

    # Missing doc row is repaired.
    MemoryVectorDoc.objects.filter(entry=entry).delete()
    result = reconcile(user=user, store=store, embedder=embedder)
    assert result["missing"] == 1
    assert MemoryVectorDoc.objects.filter(entry=entry).exists()

    # Stale hash (bypassing the write service) is repaired.
    MemoryEntry.objects.filter(pk=entry.pk).update(
        text="用户喜欢喝绿茶", content_hash="f" * 64
    )
    store.points.clear()
    result = reconcile(user=user, store=store, embedder=embedder)
    assert result["stale"] >= 1
    doc = MemoryVectorDoc.objects.get(entry=entry)
    assert doc.content_hash == "f" * 64


@pytest.mark.django_db
def test_reconcile_detects_missing_remote_point(vector_on, user, store, embedder):
    entry = make_entry(user, text="用户喜欢喝咖啡")
    sync_once(store=store, embedder=embedder)
    doc = MemoryVectorDoc.objects.get(entry=entry)
    store.points.pop(doc.point_id)

    result = reconcile(user=user, store=store, embedder=embedder)
    assert result["missing_remote"] == 1
    assert doc.point_id in store.points


@pytest.mark.django_db
def test_concurrent_update_during_sync_is_not_lost(vector_on, user, store, embedder):
    entry = make_entry(user, text="用户喜欢喝咖啡")

    class UpdatingEmbedder(FakeEmbedder):
        def __init__(self):
            super().__init__()
            self.triggered = False

        def embed_one(self, text):
            if not self.triggered:
                self.triggered = True
                # Simulate a user edit while the worker is embedding old text.
                write_service.update_entry(
                    user,
                    entry,
                    text="用户长期使用 PostgreSQL 数据库",
                    category="stack",
                )
            return super().embed_one(text)

    updating = UpdatingEmbedder()
    stats = sync_once(store=store, embedder=updating)
    # The worker noticed its claimed doc was superseded mid-flight.
    assert stats["stale"] == 1

    # The same worker loop may immediately pick up the new state; either way
    # the final state must reflect the newer text, never the stale one.
    sync_once(store=store, embedder=embedder)
    doc = MemoryVectorDoc.objects.get(entry=entry)
    doc.refresh_from_db()
    entry.refresh_from_db()
    assert doc.status == MemoryVectorDoc.Status.SYNCED
    assert doc.content_hash == entry.content_hash
    assert entry.text == "用户长期使用 PostgreSQL 数据库"
    assert store.points[doc.point_id]["payload"]["content_hash"] == entry.content_hash


@pytest.mark.django_db
def test_rebuild_user_recreates_index(vector_on, user, store, embedder):
    make_entry(user, text="用户喜欢喝咖啡")
    sync_once(store=store, embedder=embedder)
    assert store.points

    result = rebuild_user(user, store=store, embedder=embedder)
    assert result["entries"] == 1
    assert len(store.points) == 1


@pytest.mark.django_db
def test_purge_removes_vectors_and_rows(vector_on, user, store, embedder):
    make_entry(user, text="用户喜欢喝咖啡")
    sync_once(store=store, embedder=embedder)
    assert store.points

    purge_user_data(user)
    assert not MemoryEntry.objects.filter(user=user).exists()
    assert not MemoryVectorDoc.objects.filter(user=user).exists()
    assert all(
        point["payload"].get("user_id") != user.id for point in store.points.values()
    )
