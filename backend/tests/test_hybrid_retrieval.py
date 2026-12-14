import pytest
from django.test import override_settings

from apps.memory.services import write as write_service
from apps.memory.services.retrieval import retrieve, retrieve_scored
from apps.memory.services.vector import set_overrides
from apps.memory.services.vector.sync import sync_once

from .fakes import FakeEmbedder, FakeVectorStore


@pytest.mark.django_db
@override_settings(MEMORY_VECTOR_ENABLED=True)
def test_vector_recall_adds_entries_without_keyword_overlap(user):
    store = FakeVectorStore()
    embedder = FakeEmbedder()
    set_overrides(store=store, embedder=embedder)
    entry, _ = write_service.create_entry(
        user,
        text="用户长期使用 PostgreSQL 数据库",
        category="stack",
    )
    sync_once(store=store, embedder=embedder)

    results = retrieve(user, "推荐一家餐厅")
    assert entry.id in {item.id for item in results}


@pytest.mark.django_db
@override_settings(MEMORY_VECTOR_ENABLED=False)
def test_vector_disabled_uses_keywords_only(user):
    write_service.create_entry(
        user,
        text="用户长期使用 PostgreSQL 数据库",
        category="stack",
    )
    assert retrieve(user, "推荐一家餐厅") == []


@pytest.mark.django_db
@override_settings(MEMORY_VECTOR_ENABLED=True)
def test_vector_score_floor_filters_weak_hits(user):
    store = FakeVectorStore(score=0.4)
    embedder = FakeEmbedder()
    set_overrides(store=store, embedder=embedder)
    write_service.create_entry(
        user, text="用户长期使用 PostgreSQL 数据库", category="stack"
    )
    sync_once(store=store, embedder=embedder)
    # No keyword overlap and the vector score is below MEMORY_VECTOR_MIN_SCORE.
    assert retrieve(user, "推荐一家餐厅") == []


@pytest.mark.django_db
def test_top_k_limit_is_respected(user):
    entries = [
        ("用户喜欢喝咖啡", "preference"),
        ("用户正在学习算法", "study"),
        ("用户计划明年考研", "goals"),
        ("用户使用 Django 开发", "stack"),
        ("用户开发 MindFlow 项目", "project"),
    ]
    for text, category in entries:
        write_service.create_entry(user, text=text, category=category)
    assert len(retrieve(user, "用户", limit=2)) == 2


@pytest.mark.django_db
@override_settings(MEMORY_VECTOR_ENABLED=True)
def test_retrieve_scored_is_user_scoped(user, other_user):
    store = FakeVectorStore()
    embedder = FakeEmbedder()
    set_overrides(store=store, embedder=embedder)

    mine, _ = write_service.create_entry(
        user, text="用户喜欢喝咖啡", category="preference"
    )
    theirs, _ = write_service.create_entry(
        other_user, text="用户喜欢喝咖啡", category="preference"
    )
    sync_once(store=store, embedder=embedder)

    ranked = retrieve_scored(user, "咖啡")
    ids = {entry.id for entry, _score in ranked}
    assert mine.id in ids
    assert theirs.id not in ids
    assert all(isinstance(score, float) for _entry, score in ranked)
