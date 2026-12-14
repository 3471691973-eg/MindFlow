import json
import uuid

import pytest
from django.utils import timezone

from apps.external_messages.analysis import analyze_message, confirm_insight, ignore_insight
from apps.external_messages.models import ExternalMessage, MessageInsight, MessageSource
from apps.memory.models import MemoryEntry
from apps.tasks.models import Task
from tests.fakes import FakeLLMClient

LIST = "/api/v1/messages/insights"
TASKS = "/api/v1/tasks/"


def create_message(user, content="明天下午 3 点前提交项目评审材料"):
    source = MessageSource.objects.create(user=user, kind="dingtalk", name="钉钉（DWS）")
    return ExternalMessage.objects.create(
        user=user,
        source=source,
        external_id=f"dws:{uuid.uuid4()}",
        client_message_id=uuid.uuid4(),
        conversation_id="cid-1",
        conversation_type="group",
        conversation_title="项目群",
        sender_name="张三",
        content=content,
        content_type="text",
        received_at=timezone.now(),
        dedup_hash="a" * 64,
    )


def llm_payload():
    return json.dumps(
        {
            "insights": [
                {
                    "kind": "task",
                    "title": "提交项目评审材料",
                    "content": "明天下午 3 点前提交",
                    "reason": "明确截止时间",
                    "confidence": 0.9,
                    "payload": {"due_at": "2026-12-15T15:00:00+08:00", "priority": "high"},
                },
                {
                    "kind": "memory",
                    "title": "项目评审截止时间",
                    "content": "项目评审材料需在 12 月 15 日下午 3 点前提交",
                    "reason": "长期项目约束",
                    "confidence": 0.85,
                    "payload": {"category": "project", "importance": 7},
                },
            ]
        },
        ensure_ascii=False,
    )


@pytest.mark.django_db
def test_analyze_message_is_idempotent(user):
    message = create_message(user)
    client = FakeLLMClient(responses=[llm_payload()])

    first = analyze_message(message, client=client)
    second = analyze_message(message, client=client)

    assert len(first) == 2
    assert len(second) == 2
    assert len(client.calls) == 1
    assert MessageInsight.objects.filter(message=message).count() == 2
    message.refresh_from_db()
    assert message.ai_status == ExternalMessage.AIStatus.PROCESSED


@pytest.mark.django_db
def test_confirm_task_and_memory_insights(user):
    message = create_message(user)
    insights = analyze_message(message, client=FakeLLMClient(responses=[llm_payload()]))
    task_insight = next(i for i in insights if i.kind == "task")
    memory_insight = next(i for i in insights if i.kind == "memory")

    task = confirm_insight(task_insight)
    assert isinstance(task, Task)
    assert task.status == Task.Status.SUGGESTED
    assert task.source_message_id == message.id

    entry = confirm_insight(memory_insight)
    assert isinstance(entry, MemoryEntry)
    assert entry.category == "project"
    assert entry.metadata["external_message_id"] == message.id

    assert confirm_insight(task_insight).id == task.id
    assert Task.objects.count() == 1
    assert MemoryEntry.objects.count() == 1


@pytest.mark.django_db
def test_ignore_insight(user):
    message = create_message(user)
    insight = analyze_message(message, client=FakeLLMClient(responses=[llm_payload()]))[0]

    ignore_insight(insight)
    insight.refresh_from_db()
    assert insight.status == MessageInsight.Status.IGNORED


@pytest.mark.django_db
def test_insight_api_list_and_confirm_is_user_isolated(auth_client, other_auth_client, user):
    message = create_message(user)
    insight = analyze_message(message, client=FakeLLMClient(responses=[llm_payload()]))[0]

    listing = auth_client.get(LIST).json()
    assert listing["count"] == 2

    other_listing = other_auth_client.get(LIST).json()
    assert other_listing["count"] == 0

    response = auth_client.post(f"{LIST}/{insight.id}/confirm")
    assert response.status_code == 200
    assert response.json()["result_type"] in {"task", "memory", "insight"}

    other = other_auth_client.post(f"{LIST}/{insight.id}/confirm")
    assert other.status_code == 404
    assert other.json()["error"]["code"] == "INSIGHT_NOT_FOUND"


@pytest.mark.django_db
def test_task_api_state_machine(auth_client, user):
    created = auth_client.post(
        TASKS,
        {"title": "手动任务", "priority": "high"},
        format="json",
    )
    assert created.status_code == 201
    task_id = created.json()["id"]
    assert created.json()["status"] == "todo"

    completed = auth_client.post(f"{TASKS}{task_id}/complete")
    assert completed.status_code == 200
    assert completed.json()["status"] == "done"

    listing = auth_client.get(TASKS).json()
    assert listing["count"] == 1


@pytest.mark.django_db
def test_task_api_filters_idempotency_and_state_machine(auth_client, user):
    request_id = str(uuid.uuid4())
    payload = {
        "title": "准备评审材料",
        "priority": "high",
        "client_request_id": request_id,
    }

    first = auth_client.post(TASKS, payload, format="json")
    assert first.status_code == 201
    task_id = first.json()["id"]
    assert first.json()["source"] == "manual"
    assert first.json()["ai_generated"] is False

    second = auth_client.post(TASKS, payload, format="json")
    assert second.status_code == 200
    assert second.json()["id"] == task_id
    assert Task.objects.filter(user=user).count() == 1

    doing = auth_client.patch(f"{TASKS}{task_id}", {"status": "doing"}, format="json")
    assert doing.status_code == 200
    assert doing.json()["status"] == "doing"

    paused = auth_client.patch(f"{TASKS}{task_id}", {"status": "todo"}, format="json")
    assert paused.status_code == 200

    illegal = auth_client.patch(f"{TASKS}{task_id}", {"status": "done"}, format="json")
    assert illegal.status_code == 409
    assert illegal.json()["error"]["code"] == "TASK_STATE_INVALID"

    completed = auth_client.post(f"{TASKS}{task_id}/complete")
    assert completed.status_code == 200
    assert completed.json()["status"] == "done"
    assert completed.json()["completed_at"] is not None

    again = auth_client.post(f"{TASKS}{task_id}/complete")
    assert again.status_code == 200
    assert again.json()["completed_at"] == completed.json()["completed_at"]

    filtered = auth_client.get(f"{TASKS}?status=done&priority=high&search=评审").json()
    assert filtered["count"] == 1
    empty = auth_client.get(f"{TASKS}?status=todo&priority=high").json()
    assert empty["count"] == 0


@pytest.mark.django_db
def test_task_api_suggested_cancel_and_source_message_ownership(
    auth_client, other_auth_client, user
):
    message = create_message(user)
    suggestion = Task.objects.create(
        user=user,
        title="AI 建议",
        status=Task.Status.SUGGESTED,
        source=Task.Source.AI_EXTRACTION,
        ai_generated=True,
        source_message_id=message.id,
    )

    cancelled = auth_client.patch(
        f"{TASKS}{suggestion.id}", {"status": "cancelled"}, format="json"
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    created = auth_client.post(
        TASKS,
        {"title": "引用消息的任务", "source_message_id": message.id},
        format="json",
    )
    assert created.status_code == 201
    assert created.json()["source_message_id"] == message.id

    foreign = other_auth_client.post(
        TASKS,
        {"title": "越权引用", "source_message_id": message.id},
        format="json",
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "MESSAGE_NOT_FOUND"
