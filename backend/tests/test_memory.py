import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connections
from django.test import override_settings

from apps.ai.models import Conversation, Message
from apps.common.exceptions import AppError
from apps.memory.models import (
    MemoryCandidate,
    MemoryEntry,
    MemoryProfile,
    MemoryProfileSnapshot,
    MemorySettings,
)
from apps.memory.services import candidates as candidate_service
from apps.memory.services import settings as memory_settings
from apps.memory.services import write as write_service
from apps.memory.services.retrieval import get_never_mention_topics, retrieve
from apps.memory.services.summary import get_profile
from apps.memory.sensitive import refusal

from .fakes import FakeLLMClient

ENTRIES = "/api/v1/memory/entries/"
PROFILE = "/api/v1/memory/profile/"
SETTINGS = "/api/v1/memory/settings/"
CANDIDATES = "/api/v1/memory/candidates/"
FORGET = "/api/v1/memory/forget/"


def make_turn(user, content="我喜欢结论先行的回答"):
    conversation = Conversation.objects.create(user=user, title="测试", model="fake")
    user_message = Message.objects.create(
        conversation=conversation,
        user=user,
        role=Message.Role.USER,
        content=content,
        status=Message.Status.COMPLETED,
    )
    assistant_message = Message.objects.create(
        conversation=conversation,
        user=user,
        role=Message.Role.ASSISTANT,
        content="收到。",
        status=Message.Status.COMPLETED,
    )
    return conversation, user_message, assistant_message


def candidate_json(text="用户喜欢喝咖啡", category="preference"):
    return json.dumps(
        {
            "candidates": [
                {
                    "category": category,
                    "text": text,
                    "keywords": ["咖啡", "饮品", "偏好"],
                    "importance": 7,
                    "evidence": text,
                }
            ]
        },
        ensure_ascii=False,
    )


@pytest.mark.django_db
def test_create_entry_rebuilds_profile_and_is_idempotent(user):
    entry, created = write_service.create_entry(
        user,
        text="用户偏好结论先行的回答",
        category="preference",
        importance=8,
    )
    assert created is True
    profile = get_profile(user)
    assert entry.text in profile.content
    assert profile.version >= 1

    again, created_again = write_service.create_entry(
        user,
        text="用户偏好结论先行的回答",
        category="preference",
        importance=8,
    )
    assert created_again is False
    assert again.id == entry.id
    assert MemoryEntry.objects.filter(user=user, status=MemoryEntry.Status.ACTIVE).count() == 1


@pytest.mark.django_db
def test_near_duplicate_is_rejected(user):
    write_service.create_entry(
        user,
        text="用户偏好结论先行的回答",
        category="preference",
        importance=8,
    )
    with pytest.raises(AppError) as exc_info:
        write_service.create_entry(
            user,
            text="用户偏好结论先行的回复",
            category="preference",
            importance=8,
        )
    assert exc_info.value.code == "MEMORY_DUPLICATE"


@pytest.mark.django_db
def test_invalid_category_and_importance_are_rejected(user):
    with pytest.raises(AppError):
        write_service.create_entry(user, text="测试", category="fact")
    with pytest.raises(AppError):
        write_service.create_entry(user, text="用户喜欢咖啡", category="preference", importance=0)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "text",
    [
        "我的手机号是 13812345678",
        "密码：hunter2abc",
        "身份证 510108199003074512",
        "医院确诊为抑郁症",
    ],
)
def test_sensitive_content_is_rejected(user, text):
    assert refusal(text)
    with pytest.raises(AppError) as exc_info:
        write_service.create_entry(user, text=text, category="identity")
    assert exc_info.value.code == "MEMORY_SENSITIVE_REJECTED"


@pytest.mark.django_db
def test_archive_excludes_entry_from_profile(user):
    entry, _ = write_service.create_entry(
        user,
        text="用户正在开发 MindFlow 项目",
        category="project",
    )
    write_service.archive_entry(user, entry)
    assert entry.status == MemoryEntry.Status.ARCHIVED
    assert "MindFlow" not in get_profile(user).content


@pytest.mark.django_db
def test_profile_snapshot_is_created_on_change(user):
    entry, _ = write_service.create_entry(
        user,
        text="用户长期使用 Django 和 PostgreSQL",
        category="stack",
    )
    first_profile = get_profile(user)
    write_service.update_entry(
        user,
        entry,
        text="用户长期使用 Django、DRF 和 PostgreSQL",
    )
    assert MemoryProfileSnapshot.objects.filter(user=user).exists()
    snapshot = MemoryProfileSnapshot.objects.filter(user=user).latest("created_at")
    assert snapshot.content == first_profile.content


@pytest.mark.django_db
def test_capacity_limit(user):
    with override_settings(MEMORY_MAX_ACTIVE_ENTRIES=2):
        write_service.create_entry(user, text="用户偏好先给结论", category="preference")
        write_service.create_entry(user, text="用户正在学习软件工程", category="study")
        with pytest.raises(AppError) as exc_info:
            write_service.create_entry(user, text="用户喜欢阅读", category="preference")
        assert exc_info.value.code == "MEMORY_LIMIT_REACHED"


@pytest.mark.django_db
def test_memory_modes(user):
    assert memory_settings.get_mode(user) == "normal"
    memory_settings.set_mode(user, "readonly")
    with pytest.raises(AppError) as exc_info:
        write_service.create_entry(user, text="用户喜欢咖啡", category="preference")
    assert exc_info.value.code == "MEMORY_READONLY"

    memory_settings.set_mode(user, "off")
    with pytest.raises(AppError) as exc_info:
        write_service.create_entry(user, text="用户喜欢茶", category="preference")
    assert exc_info.value.code == "MEMORY_DISABLED"
    assert retrieve(user, "咖啡") == []


@pytest.mark.django_db
def test_never_mention_excludes_from_profile_and_retrieval(user):
    entry, _ = write_service.create_entry(
        user,
        text="用户喜欢喝咖啡",
        category="preference",
    )
    write_service.set_never_mention(user, entry, True)
    assert "咖啡" not in get_profile(user).content
    assert retrieve(user, "咖啡") == []


@pytest.mark.django_db
def test_never_mention_topic_is_stored(user):
    topic, created = write_service.create_never_mention_topic(user, "政治话题")
    assert created is True
    assert "政治话题" in get_never_mention_topics(user)


@pytest.mark.django_db
def test_candidate_extraction_confirm_and_reject(user):
    conversation, user_message, _ = make_turn(user)
    fake = FakeLLMClient([candidate_json()])
    created = candidate_service.extract_from_turn(user, user_message, llm_client=fake)
    assert len(created) == 1
    candidate = created[0]
    assert candidate.status == MemoryCandidate.Status.PENDING
    assert candidate.source_message_id == user_message.id

    entry, confirmed = candidate_service.confirm_candidate(user, candidate)
    assert confirmed.status == MemoryCandidate.Status.CONFIRMED
    assert entry.text == "用户喜欢喝咖啡"
    assert entry.source_message_id == user_message.id
    assert "咖啡" in get_profile(user).content

    second = candidate_service.extract_from_turn(
        user,
        user_message,
        llm_client=FakeLLMClient([candidate_json("用户喜欢喝咖啡")]),
    )
    assert second == []


@pytest.mark.django_db
def test_candidate_reject_and_patch(user):
    _, user_message, _ = make_turn(user)
    fake = FakeLLMClient([candidate_json("用户喜欢喝茶")])
    candidate = candidate_service.extract_from_turn(user, user_message, llm_client=fake)[0]

    patched = candidate_service.update_candidate(
        user,
        candidate,
        text="用户喜欢喝绿茶",
    )
    assert patched.text == "用户喜欢喝绿茶"
    rejected = candidate_service.reject_candidate(user, patched)
    assert rejected.status == MemoryCandidate.Status.REJECTED
    assert not MemoryEntry.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_forget_turn_archives_entries_and_candidates(user):
    conversation, user_message, _ = make_turn(user)
    entry, _ = write_service.create_entry(
        user,
        text="用户喜欢喝咖啡",
        category="preference",
        source_conversation=conversation,
        source_message=user_message,
    )
    candidate = MemoryCandidate.objects.create(
        user=user,
        category="preference",
        text="用户喜欢茶",
        keywords=["茶", "饮品"],
        importance=5,
        source_conversation=conversation,
        source_message=user_message,
        content_hash="c" * 64,
    )
    result = write_service.forget_turn(user, user_message.id)
    entry.refresh_from_db()
    candidate.refresh_from_db()
    assert result["archived_entries"] == 1
    assert entry.status == MemoryEntry.Status.ARCHIVED
    assert candidate.status == MemoryCandidate.Status.REJECTED


@pytest.mark.django_db
def test_memory_api_crud_and_isolation(auth_client, other_auth_client):
    created = auth_client.post(
        ENTRIES,
        {
            "text": "用户正在开发 MindFlow 项目",
            "category": "project",
            "importance": 9,
        },
        format="json",
    )
    assert created.status_code == 201
    entry_id = created.json()["id"]

    listing = auth_client.get(ENTRIES)
    assert listing.status_code == 200
    assert listing.json()["count"] == 1

    searched = auth_client.get(f"{ENTRIES}?search=MindFlow&category=project")
    assert searched.status_code == 200
    assert searched.json()["count"] == 1

    detail = auth_client.get(f"{ENTRIES}{entry_id}/")
    assert detail.status_code == 200

    patched = auth_client.patch(
        f"{ENTRIES}{entry_id}/",
        {"importance": 10},
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["importance"] == 10

    assert other_auth_client.get(f"{ENTRIES}{entry_id}/").status_code == 404
    assert other_auth_client.patch(
        f"{ENTRIES}{entry_id}/",
        {"importance": 1},
        format="json",
    ).status_code == 404
    assert other_auth_client.post(f"{ENTRIES}{entry_id}/archive/").status_code == 404
    assert other_auth_client.get(ENTRIES).json()["count"] == 0

    archived = auth_client.post(f"{ENTRIES}{entry_id}/archive/")
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"


@pytest.mark.django_db
def test_memory_profile_settings_candidates_and_forget_api(auth_client, user):
    profile = auth_client.get(PROFILE)
    assert profile.status_code == 200
    assert profile.json()["mode"] == "normal"

    empty_patch = auth_client.patch(SETTINGS, {}, format="json")
    assert empty_patch.status_code == 400
    settings_response = auth_client.patch(SETTINGS, {"mode": "readonly"}, format="json")
    assert settings_response.status_code == 200
    assert settings_response.json()["mode"] == "readonly"
    auth_client.patch(SETTINGS, {"mode": "normal"}, format="json")

    _, user_message, _ = make_turn(user)
    fake = FakeLLMClient([candidate_json("用户喜欢喝咖啡")])
    candidate = candidate_service.extract_from_turn(user, user_message, llm_client=fake)[0]
    candidates = auth_client.get(CANDIDATES)
    assert candidates.status_code == 200
    assert candidates.json()["count"] == 1

    confirmed = auth_client.post(
        f"{CANDIDATES}{candidate.id}/confirm/",
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["entry"]["text"] == "用户喜欢喝咖啡"

    disabled = auth_client.post(
        FORGET,
        {"scope": "disable"},
        format="json",
    )
    assert disabled.status_code == 200
    assert disabled.json()["mode"] == "off"


@pytest.mark.django_db
def test_memory_api_forget_entry_and_turn(auth_client, user):
    entry = auth_client.post(
        ENTRIES,
        {"text": "用户喜欢在上午工作", "category": "preference"},
        format="json",
    ).json()
    forgotten = auth_client.post(
        FORGET,
        {"scope": "entry", "entry_id": entry["id"]},
        format="json",
    )
    assert forgotten.status_code == 200
    assert forgotten.json()["entry"]["status"] == "archived"

    conversation, user_message, _ = make_turn(user)
    write_service.create_entry(
        user,
        text="用户喜欢喝咖啡",
        category="preference",
        source_conversation=conversation,
        source_message=user_message,
    )
    turn = auth_client.post(
        FORGET,
        {"scope": "turn", "message_id": user_message.id},
        format="json",
    )
    assert turn.status_code == 200
    assert turn.json()["archived_entries"] == 1


@pytest.mark.django_db
def test_memory_candidate_extraction_failure_is_non_fatal(user):
    _, user_message, _ = make_turn(user)
    fake = FakeLLMClient(error=RuntimeError("extract failed"))
    # Fake raises a non-LLM error; extract_from_turn catches it.
    assert candidate_service.extract_from_turn(user, user_message, llm_client=fake) == []


@pytest.mark.django_db(transaction=True)
def test_concurrent_same_entry_has_one_active_record(user):
    def write_once():
        try:
            write_service.create_entry(
                user,
                text="用户喜欢并发写入测试",
                category="preference",
            )
        except Exception:
            pass
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: write_once(), range(2)))

    assert MemoryEntry.objects.filter(
        user=user,
        text="用户喜欢并发写入测试",
        status=MemoryEntry.Status.ACTIVE,
    ).count() == 1


@pytest.mark.django_db
def test_candidate_is_isolated_between_users(auth_client, other_auth_client, user):
    _, user_message, _ = make_turn(user)
    candidate = candidate_service.extract_from_turn(
        user,
        user_message,
        llm_client=FakeLLMClient([candidate_json("用户喜欢喝咖啡")]),
    )[0]

    assert other_auth_client.get(f"{CANDIDATES}{candidate.id}/").status_code == 404
    assert other_auth_client.post(f"{CANDIDATES}{candidate.id}/confirm/").status_code == 404
    assert MemoryEntry.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_purge_service_removes_user_data(user):
    from apps.memory.services.purge import purge_user_data

    conversation, user_message, _ = make_turn(user)
    write_service.create_entry(
        user,
        text="用户喜欢喝咖啡",
        category="preference",
        source_conversation=conversation,
        source_message=user_message,
    )
    MemoryCandidate.objects.create(
        user=user,
        category="preference",
        text="用户喜欢茶",
        keywords=["茶", "饮品"],
        importance=5,
        source_conversation=conversation,
        source_message=user_message,
        content_hash="d" * 64,
    )

    counts = purge_user_data(user)

    assert counts["entries"] >= 1
    assert counts["conversations"] >= 1
    assert not MemoryEntry.objects.filter(user=user).exists()
    assert not MemoryCandidate.objects.filter(user=user).exists()
    assert not Conversation.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_expired_entry_is_removed_from_profile_without_duplicate_snapshots(user):
    from datetime import timedelta
    from django.utils import timezone

    entry, _ = write_service.create_entry(
        user,
        text="用户正在准备临时考试",
        category="study",
    )
    assert "临时考试" in get_profile(user).content
    snapshot_count = MemoryProfileSnapshot.objects.filter(user=user).count()

    MemoryEntry.objects.filter(pk=entry.pk).update(
        expires_at=timezone.now() - timedelta(minutes=1)
    )
    profile = get_profile(user)
    assert "临时考试" not in profile.content
    assert MemoryProfileSnapshot.objects.filter(user=user).count() == snapshot_count + 1

    get_profile(user)
    assert MemoryProfileSnapshot.objects.filter(user=user).count() == snapshot_count + 1


@pytest.mark.django_db
def test_never_mention_topic_filters_profile_and_retrieval_and_can_be_removed(user):
    relevant, _ = write_service.create_entry(
        user,
        text="用户关注政治话题",
        category="preference",
    )
    unrelated, _ = write_service.create_entry(
        user,
        text="用户喜欢喝咖啡",
        category="preference",
    )
    write_service.create_never_mention_topic(user, "政治")

    profile = get_profile(user)
    assert relevant.text not in profile.content
    assert unrelated.text in profile.content
    assert all(entry.id != relevant.id for entry in retrieve(user, "政治"))
    assert any(entry.id == unrelated.id for entry in retrieve(user, "咖啡"))

    write_service.allow_mention_topic(user, "政治")
    profile = get_profile(user)
    assert relevant.text in profile.content
    assert any(entry.id == relevant.id for entry in retrieve(user, "政治"))


@pytest.mark.django_db
def test_never_mention_topic_matching_handles_case_and_whitespace(user):
    entry, _ = write_service.create_entry(
        user,
        text="User prefers API design",
        category="preference",
    )
    write_service.create_never_mention_topic(user, "  api  ")
    assert entry.id not in {item.id for item in retrieve(user, "API")}
    write_service.allow_mention_topic(user, "API")
    assert entry.id in {item.id for item in retrieve(user, "API")}


@pytest.mark.django_db
def test_restoring_archived_entry_with_active_duplicate_returns_conflict(user):
    first, _ = write_service.create_entry(
        user,
        text="用户喜欢喝咖啡",
        category="preference",
    )
    write_service.archive_entry(user, first)
    second, _ = write_service.create_entry(
        user,
        text="用户喜欢喝咖啡",
        category="preference",
    )

    with pytest.raises(AppError) as exc_info:
        write_service.update_entry(user, first, status=MemoryEntry.Status.ACTIVE)
    assert exc_info.value.code == "MEMORY_DUPLICATE"
    assert exc_info.value.details["existing_entry_id"] == second.id


@pytest.mark.django_db
def test_restoring_archived_entry_without_duplicate_succeeds(user):
    entry, _ = write_service.create_entry(
        user,
        text="用户喜欢喝咖啡",
        category="preference",
    )
    write_service.archive_entry(user, entry)
    restored = write_service.update_entry(user, entry, status=MemoryEntry.Status.ACTIVE)
    assert restored.status == MemoryEntry.Status.ACTIVE


@pytest.mark.django_db
def test_database_enum_constraints_reject_invalid_memory_values(user):
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        MemoryEntry.objects.create(
            user=user,
            category="invalid",
            text="非法分类",
            content_hash="e" * 64,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        MemorySettings.objects.create(user=user, mode="invalid")


@pytest.mark.django_db
def test_allow_mention_api_restores_profile_entry(auth_client, user):
    entry = write_service.create_entry(
        user,
        text="用户关注政治话题",
        category="preference",
    )[0]
    muted = auth_client.post(
        FORGET,
        {"scope": "never_mention", "topic": "政治"},
        format="json",
    )
    assert muted.status_code == 200

    assert entry.text not in auth_client.get(PROFILE).json()["content"]
    restored = auth_client.post(
        FORGET,
        {"scope": "allow_mention", "topic": "政治"},
        format="json",
    )
    assert restored.status_code == 200
    assert entry.text in auth_client.get(PROFILE).json()["content"]
