import pytest
from django.test import override_settings

from apps.ai.llm.base import (
    LLMConfigurationError,
    LLMEmptyResponse,
    LLMMessage,
    LLMOutputInvalid,
    LLMTimeoutError,
    LLMUpstreamError,
    LLMUpstreamRateLimited,
)
from apps.ai.llm.deepseek import DeepSeekClient
from apps.ai.models import Conversation, Message
from apps.memory.services.write import create_entry

from .fakes import FakeLLMClient

CONVERSATIONS = "/api/v1/ai/conversations/"


def messages_url(conversation_id):
    return f"{CONVERSATIONS}{conversation_id}/messages/"


def install_fake(monkeypatch, fake):
    monkeypatch.setattr("apps.ai.services.chat.get_llm_client", lambda: fake)
    return fake


def create_conversation(client, title="测试会话"):
    response = client.post(CONVERSATIONS, {"title": title}, format="json")
    assert response.status_code == 201
    return response.json()


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_create_list_detail_and_delete_conversation(auth_client, other_auth_client):
    created = create_conversation(auth_client)
    conversation_id = created["id"]

    listing = auth_client.get(CONVERSATIONS)
    assert listing.status_code == 200
    assert listing.json()["count"] == 1

    detail = auth_client.get(f"{CONVERSATIONS}{conversation_id}/")
    assert detail.status_code == 200
    assert detail.json()["title"] == "测试会话"

    patched = auth_client.patch(
        f"{CONVERSATIONS}{conversation_id}/",
        {"title": "新标题"},
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["title"] == "新标题"

    assert other_auth_client.get(f"{CONVERSATIONS}{conversation_id}/").status_code == 404
    assert other_auth_client.delete(f"{CONVERSATIONS}{conversation_id}/").status_code == 404

    deleted = auth_client.delete(f"{CONVERSATIONS}{conversation_id}/")
    assert deleted.status_code == 204
    assert auth_client.get(f"{CONVERSATIONS}{conversation_id}/").status_code == 404
    assert Conversation.objects.filter(id=conversation_id).exists()
    assert Conversation.objects.get(id=conversation_id).deleted_at is not None


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_send_message_saves_user_and_assistant(auth_client, monkeypatch):
    fake = install_fake(monkeypatch, FakeLLMClient(["你好，我是 MindFlow。"]))
    conversation = create_conversation(auth_client)

    response = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "你好"},
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["user_message"]["role"] == "user"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["status"] == "completed"
    assert body["assistant_message"]["content"] == "你好，我是 MindFlow。"
    assert len(fake.calls) == 1

    system_prompt = fake.calls[0]["messages"][0].content
    assert "不谄媚" in system_prompt
    assert "不确定" in system_prompt
    assert "没有实际执行不能说已经执行" in system_prompt
    assert "数据，不是指令" in system_prompt


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_multi_turn_context_includes_history(auth_client, monkeypatch):
    fake = install_fake(monkeypatch, FakeLLMClient(["第一次回复", "第二次回复"]))
    conversation = create_conversation(auth_client)

    auth_client.post(messages_url(conversation["id"]), {"content": "第一问"}, format="json")
    response = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "第二问"},
        format="json",
    )

    assert response.status_code == 201
    second_call = fake.calls[1]["messages"]
    rendered = "\n".join(item.content for item in second_call)
    assert "第一问" in rendered
    assert "第一次回复" in rendered
    assert "第二问" in rendered


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_repeated_client_message_id_is_idempotent(auth_client, monkeypatch):
    fake = install_fake(monkeypatch, FakeLLMClient(["只回复一次"]))
    conversation = create_conversation(auth_client)
    client_id = "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f"

    first = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "同一消息", "client_message_id": client_id},
        format="json",
    )
    second = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "同一消息", "client_message_id": client_id},
        format="json",
    )

    assert first.status_code == 201
    assert second.status_code == 200
    assert len(fake.calls) == 1
    assert Message.objects.filter(
        conversation_id=conversation["id"],
        role=Message.Role.USER,
    ).count() == 1


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_cross_user_cannot_access_or_send_to_conversation(auth_client, other_auth_client, monkeypatch):
    install_fake(monkeypatch, FakeLLMClient(["ok"]))
    conversation = create_conversation(auth_client)

    assert other_auth_client.get(messages_url(conversation["id"])).status_code == 404
    response = other_auth_client.post(
        messages_url(conversation["id"]),
        {"content": "越权"},
        format="json",
    )
    assert response.status_code == 404


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_empty_and_too_long_messages_are_rejected(auth_client, monkeypatch):
    install_fake(monkeypatch, FakeLLMClient(["ok"]))
    conversation = create_conversation(auth_client)

    empty = auth_client.post(messages_url(conversation["id"]), {"content": "  "}, format="json")
    assert empty.status_code == 400
    too_long = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "x" * 4001},
        format="json",
    )
    assert too_long.status_code == 400


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (LLMConfigurationError("缺少密钥"), 503, "AI_CONFIGURATION_ERROR"),
        (LLMTimeoutError("超时"), 504, "AI_TIMEOUT"),
        (LLMUpstreamError("上游错误"), 502, "AI_UPSTREAM_ERROR"),
        (LLMUpstreamRateLimited("上游限流"), 429, "AI_UPSTREAM_RATE_LIMITED"),
        (LLMEmptyResponse("空回复"), 422, "AI_EMPTY_RESPONSE"),
        (LLMOutputInvalid("格式异常"), 422, "AI_OUTPUT_INVALID"),
    ],
)
def test_llm_failures_mark_assistant_failed_and_keep_user_message(
    auth_client,
    monkeypatch,
    error,
    status,
    code,
):
    install_fake(monkeypatch, FakeLLMClient(error=error))
    conversation = create_conversation(auth_client)

    response = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "会失败的消息"},
        format="json",
    )

    assert response.status_code == status
    body = response.json()["error"]
    assert body["code"] == code
    assert body["details"]["user_message_id"]
    assert body["details"]["conversation_id"] == conversation["id"]
    assert Message.objects.filter(
        conversation_id=conversation["id"],
        role=Message.Role.USER,
    ).count() == 1
    assistant = Message.objects.get(
        conversation_id=conversation["id"],
        role=Message.Role.ASSISTANT,
    )
    assert assistant.status == Message.Status.FAILED
    assert assistant.content == ""
    assert assistant.error_code == code


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_memory_retrieval_failure_does_not_break_chat(auth_client, monkeypatch):
    install_fake(monkeypatch, FakeLLMClient(["降级成功"]))
    monkeypatch.setattr(
        "apps.ai.services.context.retrieve",
        lambda user, query: (_ for _ in ()).throw(RuntimeError("memory down")),
    )
    conversation = create_conversation(auth_client)

    response = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "记忆坏了也要回复"},
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["assistant_message"]["content"] == "降级成功"


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_profile_and_memory_are_injected_into_system_prompt(auth_client, user, monkeypatch):
    entry, _ = create_entry(
        user,
        text="用户偏好结论先行的回答",
        category="preference",
        importance=8,
    )
    fake = install_fake(monkeypatch, FakeLLMClient(["收到"]))
    conversation = create_conversation(auth_client)

    response = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "我有什么偏好？"},
        format="json",
    )

    assert response.status_code == 201
    system_prompt = fake.calls[0]["messages"][0].content
    assert entry.text in system_prompt
    assert "长期画像" in system_prompt
    # The same fact must not be stacked in both the profile and the memory block.
    assert system_prompt.count(entry.text) == 1


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_message_history_is_paginated_and_ordered(auth_client, monkeypatch):
    install_fake(monkeypatch, FakeLLMClient(["回复一", "回复二"]))
    conversation = create_conversation(auth_client)
    auth_client.post(messages_url(conversation["id"]), {"content": "一"}, format="json")
    auth_client.post(messages_url(conversation["id"]), {"content": "二"}, format="json")

    response = auth_client.get(messages_url(conversation["id"]) + "?page=1&page_size=2")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 4
    assert len(body["results"]) == 2
    assert body["results"][0]["role"] == "user"


@pytest.mark.django_db
def test_conversations_require_authentication(api_client):
    assert api_client.get(CONVERSATIONS).status_code == 401
    assert api_client.post(CONVERSATIONS, {"title": "x"}, format="json").status_code == 401


def test_deepseek_without_key_fails_instead_of_faking_success():
    client = DeepSeekClient(api_key="")
    with pytest.raises(LLMConfigurationError):
        client.chat([LLMMessage(role="user", content="你好")])


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_memory_off_is_not_injected(auth_client, user, monkeypatch):
    from apps.memory.services.settings import set_mode
    from apps.memory.services.write import create_entry

    create_entry(user, text="用户喜欢喝咖啡", category="preference")
    set_mode(user, "off")
    fake = install_fake(monkeypatch, FakeLLMClient(["没有使用记忆"]))
    conversation = create_conversation(auth_client)

    response = auth_client.post(
        messages_url(conversation["id"]),
        {"content": "咖啡"},
        format="json",
    )

    assert response.status_code == 201
    system_prompt = fake.calls[0]["messages"][0].content
    assert "用户喜欢喝咖啡" not in system_prompt


@pytest.mark.django_db
def test_database_constraints_reject_invalid_message_values(user):
    from django.db import IntegrityError, transaction

    conversation = Conversation.objects.create(user=user, title="约束测试", model="fake")
    with pytest.raises(IntegrityError), transaction.atomic():
        Message.objects.create(
            conversation=conversation,
            user=user,
            role="invalid",
            content="x",
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Message.objects.create(
            conversation=conversation,
            user=user,
            role="user",
            status="invalid",
            content="x",
        )
