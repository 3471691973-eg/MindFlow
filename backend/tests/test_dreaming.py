import json

import pytest

from apps.ai.llm.base import LLMResponse
from apps.ai.models import Conversation, Message
from apps.common.exceptions import AppError
from apps.memory.models import (
    MemoryDreamingRun,
    MemoryDreamingState,
    MemoryEntry,
)
from apps.memory.services import dreaming
from apps.memory.services.summary import get_profile

from .fakes import FakeLLMClient


def extraction_json(text, evidence, *, category="preference", keywords=None):
    return json.dumps(
        {
            "candidates": [
                {
                    "category": category,
                    "text": text,
                    "keywords": keywords or ["偏好", "长期"],
                    "importance": 8,
                    "evidence": evidence,
                    "basis": "explicit",
                    "scope": "self",
                    "relation_hint": "add",
                }
            ]
        },
        ensure_ascii=False,
    )


def make_user_message(user, content, title="dream"):
    conversation = Conversation.objects.create(user=user, title=title, model="fake")
    return Message.objects.create(
        conversation=conversation,
        user=user,
        role=Message.Role.USER,
        content=content,
        status=Message.Status.COMPLETED,
    )


class SequenceLLM:
    """Returns a sequence of responses/errors, then a default reply."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def chat(self, messages, *, temperature=None, max_tokens=None):
        self.calls += 1
        item = self.outcomes.pop(0) if self.outcomes else "收到"
        if isinstance(item, Exception):
            raise item
        return LLMResponse(content=item, model="fake")


@pytest.mark.django_db
def test_dreaming_is_incremental_and_advances_cursor(user):
    first = make_user_message(user, "我喜欢结论先行的回答")
    run = dreaming.run_for_user(
        user,
        llm_client=FakeLLMClient(
            [extraction_json("用户偏好结论先行的回答", "我喜欢结论先行的回答")]
        ),
    )
    assert run.status == MemoryDreamingRun.Status.SUCCEEDED
    state = MemoryDreamingState.objects.get(user=user)
    assert state.last_message_id == first.id
    assert MemoryEntry.objects.filter(user=user).count() == 1

    second = make_user_message(user, "我一直使用 PostgreSQL 数据库")
    run2 = dreaming.run_for_user(
        user,
        llm_client=FakeLLMClient(
            [
                extraction_json(
                    "用户长期使用 PostgreSQL 数据库",
                    "我一直使用 PostgreSQL 数据库",
                    category="stack",
                    keywords=["postgresql", "数据库", "技术栈"],
                )
            ]
        ),
    )
    assert run2.counts["messages"] == 1
    state.refresh_from_db()
    assert state.last_message_id == second.id
    assert MemoryEntry.objects.filter(user=user).count() == 2

    run3 = dreaming.run_for_user(user, llm_client=FakeLLMClient([]))
    assert run3.counts["messages"] == 0
    state.refresh_from_db()
    assert state.last_message_id == second.id


@pytest.mark.django_db
def test_dreaming_rerun_is_idempotent(user):
    message = make_user_message(user, "我喜欢结论先行的回答")
    response = extraction_json("用户偏好结论先行的回答", "我喜欢结论先行的回答")
    dreaming.run_for_user(user, llm_client=FakeLLMClient([response]))
    assert MemoryEntry.objects.filter(user=user).count() == 1

    # Simulate a crash after operations executed but before the cursor advanced.
    MemoryDreamingState.objects.filter(user=user).update(last_message_id=None)
    dreaming.run_for_user(user, llm_client=FakeLLMClient([response]))
    assert MemoryEntry.objects.filter(user=user).count() == 1
    assert message.id == MemoryDreamingState.objects.get(user=user).last_message_id


@pytest.mark.django_db
def test_failure_does_not_advance_cursor_and_can_recover(user):
    message = make_user_message(user, "我喜欢结论先行的回答")
    run = dreaming.run_for_user(user, llm_client=FakeLLMClient(error=RuntimeError("llm down")))
    assert run.status == MemoryDreamingRun.Status.FAILED
    state = MemoryDreamingState.objects.get(user=user)
    assert state.last_message_id is None
    assert MemoryEntry.objects.filter(user=user).count() == 0

    recovered = dreaming.run_for_user(
        user,
        llm_client=FakeLLMClient([extraction_json("用户偏好结论先行的回答", "我喜欢结论先行的回答")]),
    )
    assert recovered.status == MemoryDreamingRun.Status.SUCCEEDED
    state.refresh_from_db()
    assert state.last_message_id == message.id
    assert MemoryEntry.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_one_user_failure_does_not_block_another(user, other_user):
    message_a = make_user_message(user, "我喜欢结论先行的回答", title="a")
    message_b = make_user_message(other_user, "我一直使用 PostgreSQL 数据库", title="b")
    run_a = dreaming.enqueue_run(user)
    run_b = dreaming.enqueue_run(other_user)

    llm = SequenceLLM(
        [
            RuntimeError("first user fails"),
            extraction_json(
                "用户长期使用 PostgreSQL 数据库",
                "我一直使用 PostgreSQL 数据库",
                category="stack",
                keywords=["postgresql", "数据库", "技术栈"],
            ),
        ]
    )
    stats = dreaming.process_pending_runs(limit=2, llm_client=llm)
    assert stats["claimed"] == 2
    assert stats["failed"] == 1
    assert stats["succeeded"] == 1

    run_a.refresh_from_db()
    run_b.refresh_from_db()
    assert run_a.status == MemoryDreamingRun.Status.FAILED
    assert run_b.status == MemoryDreamingRun.Status.SUCCEEDED
    assert MemoryEntry.objects.filter(user=user).count() == 0
    assert MemoryEntry.objects.filter(user=other_user).count() == 1
    assert MemoryDreamingState.objects.get(user=user).last_message_id is None
    assert MemoryDreamingState.objects.get(user=other_user).last_message_id == message_b.id


@pytest.mark.django_db
def test_only_one_active_run_per_user(user):
    dreaming.enqueue_run(user)
    with pytest.raises(AppError) as exc_info:
        dreaming.enqueue_run(user)
    assert exc_info.value.code == "MEMORY_DREAMING_RUNNING"
    assert MemoryDreamingRun.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_dreaming_rebuilds_profile(user):
    make_user_message(user, "我喜欢结论先行的回答")
    dreaming.run_for_user(
        user,
        llm_client=FakeLLMClient(
            [extraction_json("用户偏好结论先行的回答", "我喜欢结论先行的回答")]
        ),
    )
    assert "用户偏好结论先行的回答" in get_profile(user).content
