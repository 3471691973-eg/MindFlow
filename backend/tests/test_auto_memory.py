import pytest
from django.test import override_settings

from apps.ai.models import Conversation, Message
from apps.memory.models import MemoryCandidate, MemoryEntry
from apps.memory.services import write as write_service
from apps.memory.services.auto_write import ingest_candidates


def make_message(user, content):
    conversation = Conversation.objects.create(user=user, title="auto", model="fake")
    return Message.objects.create(
        conversation=conversation,
        user=user,
        role=Message.Role.USER,
        content=content,
        status=Message.Status.COMPLETED,
    )


def cand(
    text,
    *,
    category="preference",
    evidence="",
    keywords=None,
    basis="explicit",
    scope="self",
    relation_hint="",
    importance=8,
):
    return {
        "category": category,
        "text": text,
        "keywords": keywords or ["偏好", "长期"],
        "importance": importance,
        "evidence": evidence or text,
        "basis": basis,
        "scope": scope,
        "relation_hint": relation_hint,
        "temporal_context": "",
    }


def ingest(user, candidates, message=None, content=None):
    message = message or make_message(user, content or "用户原话")
    return ingest_candidates(
        user,
        candidates,
        source_conversation=message.conversation,
        source_message=message,
        source_content=content if content is not None else message.content,
    )


@pytest.mark.django_db
def test_explicit_preference_is_auto_written(user):
    stats = ingest(
        user,
        [cand("用户偏好结论先行的回答", evidence="我喜欢结论先行的回答", keywords=["结论先行", "偏好", "回答"])],
        content="我喜欢结论先行的回答",
    )
    assert stats["auto_written"] == 1
    assert MemoryCandidate.objects.filter(user=user).count() == 0
    entry = MemoryEntry.objects.get(user=user)
    assert entry.status == MemoryEntry.Status.ACTIVE
    assert entry.confidence >= 0.85


@pytest.mark.django_db
def test_explicit_tech_stack_is_auto_written(user):
    stats = ingest(
        user,
        [cand("用户长期使用 Django 和 PostgreSQL", category="stack", evidence="我一直用 Django 和 PostgreSQL", keywords=["django", "postgresql", "技术栈"])],
        content="我一直用 Django 和 PostgreSQL",
    )
    assert stats["auto_written"] == 1
    assert MemoryEntry.objects.filter(user=user, category="stack").count() == 1


@pytest.mark.django_db
def test_transient_chat_is_dropped(user):
    stats = ingest(
        user,
        [cand("用户今天去了超市", evidence="我今天去了超市", basis="inferred")],
        content="我今天去了超市",
    )
    assert stats["dropped"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 0
    assert MemoryCandidate.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_pure_third_person_is_not_saved_as_user_fact(user):
    stats = ingest(
        user,
        [cand("他的技术栈很强", category="stack", evidence="他的技术栈很强", basis="inferred", scope="other")],
        content="他的技术栈很强",
    )
    assert stats["dropped"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_other_person_possessive_goes_to_pending(user):
    stats = ingest(
        user,
        [cand("用户朋友的咖啡店很好", category="people", evidence="我朋友的咖啡店很好", scope="self")],
        content="我朋友的咖啡店很好",
    )
    assert stats["pending"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 0
    assert MemoryCandidate.objects.filter(user=user, status=MemoryCandidate.Status.PENDING).count() == 1


@pytest.mark.django_db
def test_inferred_fact_goes_to_pending(user):
    stats = ingest(
        user,
        [cand("用户喜欢咖啡", evidence="我喜欢咖啡", basis="inferred")],
        content="我喜欢咖啡",
    )
    assert stats["pending"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_explicit_directive_raises_confidence_to_pending(user):
    stats = ingest(
        user,
        [cand("用户想学吉他", category="goals", evidence="我想学吉他", basis="inferred")],
        content="记住我想学吉他",
    )
    assert stats["pending"] == 1
    assert MemoryCandidate.objects.count() == 1


@pytest.mark.django_db
def test_sensitive_candidate_is_rejected(user):
    stats = ingest(
        user,
        [cand("用户手机号 13812345678", category="identity", evidence="我的手机号是 13812345678")],
        content="我的手机号是 13812345678",
    )
    assert stats["rejected"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 0
    assert MemoryCandidate.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_duplicate_candidate_does_not_create_second_entry(user):
    message = make_message(user, "我喜欢结论先行的回答")
    first = ingest(
        user,
        [cand("用户偏好结论先行的回答", evidence="我喜欢结论先行的回答", keywords=["结论先行", "偏好", "回答"])],
        message=message,
    )
    second = ingest(
        user,
        [cand("用户偏好结论先行的回答", evidence="我喜欢结论先行的回答", keywords=["结论先行", "偏好", "回答"])],
        message=message,
    )
    assert first["auto_written"] == 1
    assert second["noop"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_new_fact_supersedes_old_entry(user):
    write_service.create_entry(
        user,
        text="用户使用 Django 4.2 开发",
        category="stack",
        keywords=["django", "版本", "后端"],
        importance=7,
    )
    old = MemoryEntry.objects.get(user=user)
    stats = ingest(
        user,
        [
            cand(
                "用户已升级到 Django 5.2 开发",
                category="stack",
                evidence="我现在升级到 Django 5.2 开发",
                keywords=["django", "版本", "升级"],
            )
        ],
        content="我现在升级到 Django 5.2 开发",
    )
    assert stats["updated"] == 1
    old.refresh_from_db()
    new = MemoryEntry.objects.get(user=user, status=MemoryEntry.Status.ACTIVE)
    assert old.status == MemoryEntry.Status.SUPERSEDED
    assert old.superseded_by_id == new.id
    assert new.text == "用户已升级到 Django 5.2 开发"


@pytest.mark.django_db
def test_supplement_keeps_old_entry_active(user):
    write_service.create_entry(
        user,
        text="用户正在学习 Django 后端开发",
        category="stack",
        keywords=["django", "后端", "框架"],
        importance=7,
    )
    stats = ingest(
        user,
        [
            cand(
                "用户也开始学习 FastAPI 后端开发",
                category="stack",
                evidence="我也开始学习 FastAPI 后端开发",
                keywords=["django", "后端", "fastapi"],
            )
        ],
        content="我也开始学习 FastAPI 后端开发",
    )
    assert stats["supplemented"] == 1
    assert MemoryEntry.objects.filter(user=user, status=MemoryEntry.Status.ACTIVE).count() == 2
    new = MemoryEntry.objects.get(user=user, text="用户也开始学习 FastAPI 后端开发")
    assert new.metadata.get("supplements") is not None


@pytest.mark.django_db
def test_hypothetical_is_dropped(user):
    stats = ingest(
        user,
        [
            cand(
                "用户以后可能会学习 Rust",
                category="goals",
                evidence="如果我以后学 Rust，可能会用它写 CLI 工具",
                keywords=["rust", "学习", "可能"],
            )
        ],
        content="如果我以后学 Rust，可能会用它写 CLI 工具。",
    )
    assert stats["dropped"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_correction_updates_old_fact_via_shared_entity(user):
    write_service.create_entry(
        user,
        text="用户偏好使用 OpenAI API 开发",
        category="preference",
        keywords=["openai", "api", "偏好"],
    )
    old = MemoryEntry.objects.get(user=user)
    stats = ingest(
        user,
        [
            cand(
                "用户现在更倾向于使用 DeepSeek API，不再使用 OpenAI",
                category="preference",
                evidence="我现在更倾向于使用 DeepSeek API，不再用 OpenAI 了",
                keywords=["deepseek", "api", "偏好"],
                relation_hint="update",
            )
        ],
        content="我现在更倾向于使用 DeepSeek API，不再用 OpenAI 了。",
    )
    assert stats["updated"] == 1
    old.refresh_from_db()
    assert old.status == MemoryEntry.Status.SUPERSEDED
    assert old.superseded_by_id is not None


@pytest.mark.django_db
def test_containment_duplicate_is_noop(user):
    write_service.create_entry(
        user,
        text="用户长期使用 Django 和 PostgreSQL 进行后端开发",
        category="stack",
        keywords=["django", "postgresql", "后端"],
    )
    stats = ingest(
        user,
        [
            cand(
                "用户长期使用 Django 和 PostgreSQL",
                category="stack",
                evidence="我长期使用 Django 和 PostgreSQL",
                keywords=["django", "postgresql", "后端"],
            )
        ],
        content="我长期使用 Django 和 PostgreSQL。",
    )
    assert stats["noop"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_conflict_hint_goes_to_pending(user):
    write_service.create_entry(
        user,
        text="用户使用 Django 开发",
        category="stack",
        keywords=["django", "后端", "框架"],
    )
    stats = ingest(
        user,
        [
            cand(
                "用户不使用 Django 开发",
                category="stack",
                evidence="我不用 Django 了",
                keywords=["django", "后端", "不用"],
                relation_hint="conflict",
            )
        ],
        content="我不用 Django 了",
    )
    assert stats["pending"] == 1
    assert MemoryCandidate.objects.filter(user=user, status=MemoryCandidate.Status.PENDING).count() == 1


@pytest.mark.django_db
@override_settings(MEMORY_MAX_ACTIVE_ENTRIES=1)
def test_capacity_limit_parks_candidate(user):
    write_service.create_entry(
        user,
        text="用户正在开发 MindFlow 项目",
        category="project",
    )
    stats = ingest(
        user,
        [cand("用户长期使用 PostgreSQL 数据库", category="stack", evidence="我一直用 PostgreSQL 数据库", keywords=["postgresql", "数据库", "技术栈"])],
        content="我一直用 PostgreSQL 数据库",
    )
    assert stats["pending"] == 1
    parked = MemoryCandidate.objects.get(user=user, status=MemoryCandidate.Status.PENDING)
    assert parked.metadata.get("blocked") == "capacity"


@pytest.mark.django_db
@pytest.mark.parametrize("mode", ["readonly", "off"])
def test_readonly_and_off_do_not_write_or_park_candidates(user, mode):
    from apps.memory.services.settings import set_mode

    set_mode(user, mode)
    stats = ingest(
        user,
        [cand("用户偏好结论先行的回答", evidence="我喜欢结论先行的回答", keywords=["结论先行", "偏好", "回答"])],
        content="我喜欢结论先行的回答",
    )
    assert stats["auto_written"] == 0
    assert stats["pending"] == 0
    assert MemoryEntry.objects.filter(user=user).count() == 0
    assert MemoryCandidate.objects.filter(user=user).count() == 0


@pytest.mark.django_db
@override_settings(MEMORY_AUTO_WRITE_ENABLED=False)
def test_auto_write_disabled_parks_high_confidence_candidate(user):
    stats = ingest(
        user,
        [cand("用户偏好结论先行的回答", evidence="我喜欢结论先行的回答", keywords=["结论先行", "偏好", "回答"])],
        content="我喜欢结论先行的回答",
    )
    assert stats["pending"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 0
