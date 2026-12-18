from __future__ import annotations

import io
import json
import socket
import urllib.error
import urllib.request

import pytest

from apps.ai.llm.base import (
    LLMConfigurationError,
    LLMEmptyResponse,
    LLMMessage,
    LLMOutputInvalid,
    LLMQuotaExceeded,
    LLMTimeoutError,
    LLMUpstreamError,
    LLMUpstreamRateLimited,
)
from apps.ai.llm.deepseek import DeepSeekClient


class _FakeHttpResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _success_body(content="{}", *, finish_reason="stop", choices=None, usage=None):
    if choices is None:
        choices = [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish_reason,
            }
        ]
    payload = {
        "id": "chatcmpl-test",
        "model": "deepseek-chat",
        "choices": choices,
        "usage": usage or {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
    }
    return json.dumps(payload).encode("utf-8")


def _client(monkeypatch, *, bodies=None, errors=None, max_retries=0, json_mode=False):
    """Monkeypatch urlopen with a queue of bodies or raised exceptions."""
    bodies = list(bodies or [_success_body()])
    errors = list(errors or [])
    calls = []
    captured_requests = []

    def fake_urlopen(request, timeout=None):
        captured_requests.append(request)
        calls.append({"url": request.full_url, "data": json.loads(request.data.decode("utf-8"))})
        if errors:
            exc = errors.pop(0)
            if isinstance(exc, BaseException):
                raise exc
        body = bodies.pop(0) if bodies else _success_body()
        return _FakeHttpResponse(body)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr("apps.ai.llm.deepseek.time.sleep", lambda *_: None)
    client = DeepSeekClient(
        api_key="test-key",
        base_url="https://api.deepseek.com",
        model="deepseek-chat",
        timeout=5,
        max_retries=max_retries,
    )
    return client, calls, captured_requests


def test_normal_json_output_and_json_mode_payload(monkeypatch):
    client, calls, requests = _client(monkeypatch, json_mode=True)
    response = client.chat(
        [LLMMessage(role="user", content="output json")],
        temperature=0.1,
        max_tokens=500,
        json_mode=True,
    )
    assert response.content == "{}"
    assert response.model == "deepseek-chat"
    assert response.prompt_tokens == 12
    assert response.completion_tokens == 8
    assert response.total_tokens == 20
    assert response.finish_reason == "stop"
    sent = calls[0]["data"]
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["model"] == "deepseek-chat"
    assert sent["stream"] is False
    assert requests[0].full_url == "https://api.deepseek.com/chat/completions"


def test_json_mode_not_sent_when_disabled(monkeypatch):
    client, calls, _ = _client(monkeypatch)
    client.chat([LLMMessage(role="user", content="hi")])
    assert "response_format" not in calls[0]["data"]


def test_empty_choices_raises_empty_response(monkeypatch):
    client, _, _ = _client(monkeypatch, bodies=[_success_body(choices=[])])
    with pytest.raises(LLMEmptyResponse) as exc:
        client.chat([LLMMessage(role="user", content="x")])
    assert exc.value.code == "AI_EMPTY_RESPONSE"


def test_empty_content_raises_empty_response(monkeypatch):
    client, _, _ = _client(monkeypatch, bodies=[_success_body(content="   ")])
    with pytest.raises(LLMEmptyResponse):
        client.chat([LLMMessage(role="user", content="x")])


def test_malformed_json_raises_output_invalid(monkeypatch):
    client, _, _ = _client(monkeypatch, bodies=[b"not json"])
    with pytest.raises(LLMOutputInvalid):
        client.chat([LLMMessage(role="user", content="x")])


def test_finish_reason_length_raises_output_invalid(monkeypatch):
    client, _, _ = _client(
        monkeypatch, bodies=[_success_body(content='{"tasks":[', finish_reason="length")]
    )
    with pytest.raises(LLMOutputInvalid) as exc:
        client.chat([LLMMessage(role="user", content="x")])
    assert "截断" in exc.value.message


def test_finish_reason_content_filter_raises_output_invalid(monkeypatch):
    client, _, _ = _client(
        monkeypatch, bodies=[_success_body(content="", finish_reason="content_filter")]
    )
    with pytest.raises(LLMOutputInvalid):
        client.chat([LLMMessage(role="user", content="x")])


def test_missing_message_object_raises_output_invalid(monkeypatch):
    client, _, _ = _client(
        monkeypatch,
        bodies=[_success_body(choices=[{"finish_reason": "stop"}])],
    )
    with pytest.raises(LLMOutputInvalid):
        client.chat([LLMMessage(role="user", content="x")])


@pytest.mark.parametrize("status", [401, 403])
def test_auth_errors_raise_configuration_error_without_retry(monkeypatch, status):
    error = urllib.error.HTTPError(
        "https://api.deepseek.com/chat/completions", status, "auth", {}, io.BytesIO(b"{}")
    )
    client, calls, _ = _client(monkeypatch, errors=[error], max_retries=2)
    with pytest.raises(LLMConfigurationError):
        client.chat([LLMMessage(role="user", content="x")])
    assert len(calls) == 1


def test_insufficient_balance_402_raises_quota_without_retry(monkeypatch):
    error = urllib.error.HTTPError(
        "https://api.deepseek.com/chat/completions", 402, "balance", {}, io.BytesIO(b"{}")
    )
    client, calls, _ = _client(monkeypatch, errors=[error], max_retries=2)
    with pytest.raises(LLMQuotaExceeded) as exc:
        client.chat([LLMMessage(role="user", content="x")])
    assert exc.value.code == "AI_QUOTA_EXCEEDED"
    assert len(calls) == 1


def test_rate_limit_retries_then_raises(monkeypatch):
    error = urllib.error.HTTPError(
        "https://api.deepseek.com/chat/completions", 429, "rate", {}, io.BytesIO(b"{}")
    )
    client, calls, _ = _client(
        monkeypatch,
        errors=[error, error, error],
        max_retries=2,
    )
    with pytest.raises(LLMUpstreamRateLimited) as exc:
        client.chat([LLMMessage(role="user", content="x")])
    assert exc.value.code == "AI_UPSTREAM_RATE_LIMITED"
    assert len(calls) == 3


def test_5xx_retries_then_succeeds(monkeypatch):
    error = urllib.error.HTTPError(
        "https://api.deepseek.com/chat/completions", 500, "server", {}, io.BytesIO(b"{}")
    )
    client, calls, _ = _client(
        monkeypatch,
        errors=[error],
        bodies=[_success_body(content='{"ok": true}')],
        max_retries=2,
    )
    response = client.chat([LLMMessage(role="user", content="x")])
    assert response.content == '{"ok": true}'
    assert len(calls) == 2


def test_4xx_bad_request_is_not_retried(monkeypatch):
    error = urllib.error.HTTPError(
        "https://api.deepseek.com/chat/completions", 400, "bad", {}, io.BytesIO(b"{}")
    )
    client, calls, _ = _client(monkeypatch, errors=[error], max_retries=2)
    with pytest.raises(LLMUpstreamError) as exc:
        client.chat([LLMMessage(role="user", content="x")])
    assert exc.value.retryable is False
    assert len(calls) == 1


def test_timeout_retries_then_raises_timeout(monkeypatch):
    client, calls, _ = _client(
        monkeypatch,
        errors=[socket.timeout("timeout"), socket.timeout("timeout"), socket.timeout("timeout")],
        max_retries=2,
    )
    with pytest.raises(LLMTimeoutError) as exc:
        client.chat([LLMMessage(role="user", content="x")])
    assert exc.value.code == "AI_TIMEOUT"
    assert len(calls) == 3


def test_missing_api_key_raises_configuration_error():
    client = DeepSeekClient(api_key="")
    with pytest.raises(LLMConfigurationError):
        client.chat([LLMMessage(role="user", content="x")])


@pytest.mark.django_db
def test_pipeline_does_not_persist_results_when_provider_rejects(auth_client, user):
    from apps.external_messages.models import AIInsight, AnalysisRun, TaskCandidate
    from apps.external_messages.m7.pipeline import run_analysis
    from apps.external_messages.m7.scheduler import claim_next_run
    from tests.auth_helpers import authorize_conversation
    from tests.fakes import FakeLLMClient

    authorize_conversation(user, "cid-1")
    response = auth_client.post(
        "/api/v1/messages/ingest",
        {
            "source": "dingtalk",
            "items": [
                {
                    "external_id": "dws:provider-fail",
                    "conversation_id": "cid-1",
                    "conversation_type": "group",
                    "sender_name": "张三",
                    "content": "明天之前提交项目报告",
                    "content_type": "text",
                    "received_at": "2026-12-15T09:00:00Z",
                }
            ],
        },
        format="json",
    )
    assert response.status_code == 200
    run = claim_next_run()
    result = run_analysis(run, client=FakeLLMClient(error=LLMQuotaExceeded("余额不足")))
    assert result.status == AnalysisRun.Status.FAILED
    assert result.error_code == "AI_QUOTA_EXCEEDED"
    assert TaskCandidate.objects.count() == 0
    assert AIInsight.objects.count() == 0
