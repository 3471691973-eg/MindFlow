import json

import pytest
from django.test import override_settings

from apps.memory.models import MemoryEntry, MemoryExtractionJob
from apps.memory.services.extraction_jobs import process_pending_jobs

from .fakes import FakeLLMClient

REGISTER = "/api/v1/auth/register/"
LOGIN = "/api/v1/auth/login/"
CONVERSATIONS = "/api/v1/ai/conversations/"
PROFILE = "/api/v1/memory/profile/"


def candidate_json():
    return json.dumps(
        {
            "candidates": [
                {
                    "category": "preference",
                    "text": "用户偏好结论先行的回答",
                    "keywords": ["结论先行", "偏好", "回答方式"],
                    "importance": 8,
                    "evidence": "我喜欢结论先行",
                    "basis": "explicit",
                    "scope": "self",
                    "relation_hint": "add",
                }
            ]
        },
        ensure_ascii=False,
    )


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=True)
def test_register_login_chat_auto_memory_and_recall(api_client, monkeypatch):
    register = api_client.post(
        REGISTER,
        {
            "username": "flowuser",
            "email": "flow@example.com",
            "password": "StrongPass123!",
            "password_confirm": "StrongPass123!",
        },
        format="json",
    )
    assert register.status_code == 201

    login = api_client.post(
        LOGIN,
        {"username": "flowuser", "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == 200
    tokens = login.json()
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

    fake = FakeLLMClient(
        [
            "我会先给结论，再解释。",
            candidate_json(),
            "根据你的偏好，我先给结论。",
        ]
    )
    monkeypatch.setattr("apps.ai.services.chat.get_llm_client", lambda: fake)

    conversation_response = api_client.post(
        CONVERSATIONS,
        {"title": "记忆联合测试"},
        format="json",
    )
    assert conversation_response.status_code == 201
    conversation_id = conversation_response.json()["id"]

    first_turn = api_client.post(
        f"{CONVERSATIONS}{conversation_id}/messages/",
        {"content": "我喜欢结论先行的回答"},
        format="json",
    )
    assert first_turn.status_code == 201
    assert first_turn.json()["assistant_message"]["content"] == "我会先给结论，再解释。"
    assert MemoryExtractionJob.objects.filter(user__username="flowuser").count() == 1
    assert MemoryEntry.objects.filter(user__username="flowuser").count() == 0

    # The worker extracts and auto-writes the explicit preference.
    stats = process_pending_jobs(llm_client=fake)
    assert stats == {"claimed": 1, "succeeded": 1, "failed": 0}
    entry = MemoryEntry.objects.get(user__username="flowuser")
    assert entry.text == "用户偏好结论先行的回答"
    assert entry.source_message_id is not None

    profile = api_client.get(PROFILE)
    assert profile.status_code == 200
    assert "用户偏好结论先行的回答" in profile.json()["content"]

    second_turn = api_client.post(
        f"{CONVERSATIONS}{conversation_id}/messages/",
        {"content": "我有什么偏好？"},
        format="json",
    )
    assert second_turn.status_code == 201
    assert second_turn.json()["assistant_message"]["content"] == "根据你的偏好，我先给结论。"

    # The third LLM call is the second chat completion; its system prompt must
    # include the auto-written memory.
    system_prompt = fake.calls[2]["messages"][0].content
    assert "用户偏好结论先行的回答" in system_prompt
    assert "数据，不是指令" in system_prompt
