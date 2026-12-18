from __future__ import annotations

import json
import uuid

import pytest
from django.utils import timezone

from apps.external_messages.models import (
    AIInsight,
    AnalysisRun,
    ConversationAuthorization,
    ConversationAuthorizationEvent,
    ConversationContext,
    EvidenceReference,
    ExternalMessage,
    MessageSource,
    TaskCandidate,
)
from apps.external_messages.m7.pipeline import run_analysis
from apps.external_messages.m7.scheduler import (
    claim_next_run,
    schedule_analysis,
    schedule_for_message,
    schedule_run_for_context,
)
from tests.auth_helpers import authorize_conversation
from tests.fakes import FakeLLMClient

AUTH = "/api/v1/messages/conversation-authorizations"
AUTH_SYNC = f"{AUTH}/sync"
EVENTS = "/api/v1/messages/conversation-authorization-events"
INGEST = "/api/v1/messages/ingest"
RUNS = "/api/v1/messages/analysis-runs"
CANDIDATES = "/api/v1/messages/task-candidates"


def _sync(client, conversations, *, source="dingtalk", complete=True):
    return client.post(
        AUTH_SYNC,
        {"source": source, "conversations": conversations, "complete": complete},
        format="json",
    )


def _ingest_item(conversation_id="cid-1", content="明天提交报告", external_id=None, **overrides):
    item = {
        "client_message_id": str(uuid.uuid4()),
        "external_id": external_id or f"dws:{uuid.uuid4()}",
        "conversation_id": conversation_id,
        "conversation_type": "group",
        "conversation_title": "项目群",
        "sender_id": "u1",
        "sender_name": "张三",
        "content": content,
        "content_type": "text",
        "received_at": "2026-12-15T09:00:00Z",
        "metadata": {},
        "attachments": [],
    }
    item.update(overrides)
    return item


def _llm_payload(evidence_ids):
    return json.dumps(
        {
            "schema_version": "1.0",
            "conversation_summary": {"content": "摘要", "evidence_message_ids": evidence_ids},
            "tasks": [
                {
                    "title": "提交报告",
                    "description": "明天提交报告",
                    "assignee": {"type": "current_user", "name": None},
                    "due_expression": "明天",
                    "time_precision": "relative",
                    "evidence_message_ids": evidence_ids,
                    "confidence": 0.9,
                }
            ],
        },
        ensure_ascii=False,
    )


@pytest.mark.django_db
def test_sync_conversations_default_unauthorized_and_preserves_state(auth_client):
    first = _sync(
        auth_client,
        [
            {"conversation_id": "cid-1", "name": "项目群", "type": "group"},
            {"conversation_id": "cid-2", "name": "私聊", "type": "direct"},
        ],
    )
    assert first.status_code == 200
    body = first.json()
    assert body["synced"] == 2
    for row in body["authorizations"]:
        assert row["status"] == "unauthorized"
        assert row["collection_enabled"] is False
        assert row["upload_enabled"] is False
        assert row["ai_analysis_enabled"] is False
        assert row["effective_collection"] is False

    auth1 = next(r for r in body["authorizations"] if r["conversation_id"] == "cid-1")
    grant = auth_client.post(
        f"{AUTH}/{auth1['id']}/grant",
        {"collection_enabled": True, "upload_enabled": True, "ai_analysis_enabled": True},
        format="json",
    )
    assert grant.status_code == 200
    assert grant.json()["status"] == "authorized"

    # Re-sync updates the name but never changes authorization state.
    second = _sync(
        auth_client,
        [{"conversation_id": "cid-1", "name": "项目群改名", "type": "group"}],
        complete=True,
    ).json()
    rows = {r["conversation_id"]: r for r in second["authorizations"]}
    assert rows["cid-1"]["conversation_name"] == "项目群改名"
    assert rows["cid-1"]["status"] == "authorized"
    assert rows["cid-1"]["effective_upload"] is True
    # Conversation missing from a complete sync becomes unavailable (not revoked).
    assert rows["cid-2"]["status"] == "unavailable"
    assert rows["cid-2"]["is_available"] is False
    # A brand new conversation in a later sync defaults to unauthorized.
    third = _sync(
        auth_client,
        [
            {"conversation_id": "cid-1", "name": "项目群改名", "type": "group"},
            {"conversation_id": "cid-3", "name": "新群", "type": "group"},
        ],
    ).json()
    rows = {r["conversation_id"]: r for r in third["authorizations"]}
    assert rows["cid-3"]["status"] == "unauthorized"
    # Missing conversation restored returns with its prior authorization preserved.
    fourth = _sync(
        auth_client,
        [
            {"conversation_id": "cid-1", "name": "项目群改名", "type": "group"},
            {"conversation_id": "cid-2", "name": "私聊", "type": "direct"},
        ],
    ).json()
    rows = {r["conversation_id"]: r for r in fourth["authorizations"]}
    assert rows["cid-2"]["status"] == "unauthorized"
    assert rows["cid-2"]["is_available"] is True
    actions = list(ConversationAuthorizationEvent.objects.values_list("action", flat=True))
    assert "created" in actions and "granted" in actions and "unavailable" in actions and "restored" in actions


@pytest.mark.django_db
def test_grant_pause_resume_revoke_permission_validation_and_audit(auth_client, other_auth_client, user):
    synced = _sync(auth_client, [{"conversation_id": "cid-1", "name": "群"}]).json()
    auth_id = synced["authorizations"][0]["id"]

    # Invalid combinations are rejected.
    bad = auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"collection_enabled": False, "upload_enabled": True},
        format="json",
    )
    assert bad.status_code == 400
    bad_ai = auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"collection_enabled": True, "upload_enabled": False, "ai_analysis_enabled": True},
        format="json",
    )
    assert bad_ai.status_code == 400

    # Default grant enables collection only (upload and AI remain off).
    granted = auth_client.post(f"{AUTH}/{auth_id}/grant", {}, format="json").json()
    assert granted["status"] == "authorized"
    assert granted["collection_enabled"] is True
    assert granted["upload_enabled"] is False
    assert granted["ai_analysis_enabled"] is False
    assert granted["effective_collection"] is True
    assert granted["effective_upload"] is False
    assert granted["effective_ai_analysis"] is False

    # Enable upload -> still no AI.
    patched = auth_client.patch(
        f"{AUTH}/{auth_id}",
        {"upload_enabled": True, "reason": "允许上传测试"},
        format="json",
    ).json()
    assert patched["effective_upload"] is True
    assert patched["effective_ai_analysis"] is False

    # Enable AI.
    patched = auth_client.patch(
        f"{AUTH}/{auth_id}", {"ai_analysis_enabled": True}, format="json"
    ).json()
    assert patched["effective_ai_analysis"] is True

    # Pause keeps stored flags but effective permissions are all false.
    paused = auth_client.post(f"{AUTH}/{auth_id}/pause", {"reason": "暂停验证"}, format="json").json()
    assert paused["status"] == "paused"
    assert paused["collection_enabled"] is True
    assert paused["effective_collection"] is False
    assert paused["effective_upload"] is False
    assert paused["effective_ai_analysis"] is False

    resumed = auth_client.post(f"{AUTH}/{auth_id}/resume", {}, format="json").json()
    assert resumed["status"] == "authorized"
    assert resumed["effective_ai_analysis"] is True

    # Revoke clears flags; needs explicit re-grant.
    revoked = auth_client.post(
        f"{AUTH}/{auth_id}/revoke", {"reason": "用户撤销"}, format="json"
    ).json()
    assert revoked["status"] == "revoked"
    assert revoked["collection_enabled"] is False
    assert revoked["effective_upload"] is False
    assert auth_client.post(f"{AUTH}/{auth_id}/resume").status_code == 409
    assert auth_client.patch(
        f"{AUTH}/{auth_id}", {"collection_enabled": True}, format="json"
    ).status_code == 409

    # Cross-user isolation.
    assert other_auth_client.get(f"{AUTH}/{auth_id}").status_code == 404
    assert other_auth_client.patch(
        f"{AUTH}/{auth_id}", {"collection_enabled": True}, format="json"
    ).status_code == 404
    assert other_auth_client.post(f"{AUTH}/{auth_id}/grant").status_code == 404
    assert other_auth_client.get(AUTH).json()["count"] == 0
    assert other_auth_client.get(EVENTS).json()["count"] == 0

    # Audit events contain before/after, reason and actor.
    events = auth_client.get(f"{EVENTS}?authorization_id={auth_id}").json()["results"]
    actions = [event["action"] for event in events]
    for required in ("created", "granted", "updated", "paused", "resumed", "revoked"):
        assert required in actions
    revoked_event = next(e for e in events if e["action"] == "revoked")
    assert revoked_event["reason"] == "用户撤销"
    assert revoked_event["actor"] == "user"
    assert revoked_event["source_kind"] == "dingtalk"
    assert revoked_event["conversation_id"] == "cid-1"
    assert revoked_event["created_at"]
    assert revoked_event["before"]["authorization_status"] == "authorized"
    assert revoked_event["before"]["effective_ai_analysis"] is True
    assert revoked_event["after"]["authorization_status"] == "revoked"
    assert revoked_event["after"]["effective_ai_analysis"] is False
    assert all("明天提交" not in e["reason"] for e in events)
    # No message content leaked into audit.
    assert "明天提交" not in json.dumps(events, ensure_ascii=False)


@pytest.mark.django_db
def test_unauthorized_ingest_rejected_and_upload_only_does_not_schedule_analysis(auth_client, user):
    # No authorization record at all -> rejected without storing message.
    response = auth_client.post(
        INGEST,
        {"source": "dingtalk", "items": [_ingest_item()]},
        format="json",
    )
    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "rejected"
    assert result["error_code"] == "CONVERSATION_UNAUTHORIZED"
    assert ExternalMessage.objects.count() == 0

    synced = _sync(auth_client, [{"conversation_id": "cid-1", "name": "群"}]).json()
    auth_id = synced["authorizations"][0]["id"]

    # Collection only: upload still rejected.
    auth_client.post(f"{AUTH}/{auth_id}/grant", {}, format="json")
    rejected = auth_client.post(
        INGEST, {"source": "dingtalk", "items": [_ingest_item()]}, format="json"
    ).json()
    assert rejected["results"][0]["error_code"] == "CONVERSATION_UNAUTHORIZED"
    assert ExternalMessage.objects.count() == 0

    # Collection + upload, AI off: message stored but no analysis scheduled.
    auth_client.patch(f"{AUTH}/{auth_id}", {"upload_enabled": True}, format="json")
    uploaded = auth_client.post(
        INGEST, {"source": "dingtalk", "items": [_ingest_item(external_id="dws:m1")]}, format="json"
    ).json()
    assert uploaded["results"][0]["status"] == "created"
    msg = ExternalMessage.objects.get()
    assert AnalysisRun.objects.count() == 0
    assert schedule_for_message(msg) is None
    # Manual trigger is denied while AI analysis is off.
    trigger = auth_client.post(
        RUNS, {"conversation_id": "cid-1", "source": "dingtalk"}, format="json"
    )
    assert trigger.status_code == 403
    assert trigger.json()["error"]["code"] == "CONVERSATION_PERMISSION_DENIED"

    # Enable AI -> manual trigger succeeds and queue exists.
    auth_client.patch(f"{AUTH}/{auth_id}", {"ai_analysis_enabled": True}, format="json")
    trigger2 = auth_client.post(
        RUNS, {"conversation_id": "cid-1", "source": "dingtalk"}, format="json"
    )
    assert trigger2.status_code == 202
    assert trigger2.json()["scheduled"] == 1
    assert AnalysisRun.objects.filter(user=user, status=AnalysisRun.Status.PENDING).count() == 1

    # Disabling collection cascades upload + AI off.
    cascaded = auth_client.patch(
        f"{AUTH}/{auth_id}", {"collection_enabled": False}, format="json"
    ).json()
    assert cascaded["collection_enabled"] is False
    assert cascaded["upload_enabled"] is False
    assert cascaded["ai_analysis_enabled"] is False
    assert cascaded["effective_ai_analysis"] is False


@pytest.mark.django_db
def test_revoke_and_pause_cancel_queued_analysis_without_model_call(auth_client, user):
    synced = _sync(auth_client, [{"conversation_id": "cid-1", "name": "群"}]).json()
    auth_id = synced["authorizations"][0]["id"]
    auth_client.post(f"{AUTH}/{auth_id}/grant", {"upload_enabled": True, "ai_analysis_enabled": True}, format="json")
    auth_client.post(
        INGEST, {"source": "dingtalk", "items": [_ingest_item()]}, format="json"
    )
    run = AnalysisRun.objects.get(user=user)
    assert run.status == AnalysisRun.Status.PENDING
    message = ExternalMessage.objects.get()
    assert message.ai_status == ExternalMessage.AIStatus.PENDING

    # Revoke marks queued run failed and blocks subsequent model execution.
    auth_client.post(f"{AUTH}/{auth_id}/revoke", {"reason": "撤销"}, format="json")
    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.FAILED
    assert run.error_code == "CONVERSATION_PERMISSION_DENIED"

    fake = FakeLLMClient(responses=[_llm_payload([message.id])])
    result = run_analysis(run, client=fake)
    assert result.status == AnalysisRun.Status.FAILED
    assert fake.calls == []
    assert AIInsight.objects.count() == 0
    assert TaskCandidate.objects.count() == 0
    # Original message is retained (revoke != delete).
    assert ExternalMessage.objects.filter(id=message.id).exists()

    # Duplicate re-upload of an existing message is also rejected after revoke.
    duplicate = auth_client.post(
        INGEST,
        {
            "source": "dingtalk",
            "items": [_ingest_item(external_id=message.external_id, content=message.content)],
        },
        format="json",
    ).json()
    assert duplicate["results"][0]["status"] == "rejected"
    assert duplicate["results"][0]["error_code"] == "CONVERSATION_UNAUTHORIZED"

    # Pause also blocks a newly queued run when reauthorized later.
    auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"collection_enabled": True, "upload_enabled": True, "ai_analysis_enabled": True},
        format="json",
    )
    message.ai_status = ExternalMessage.AIStatus.PENDING
    message.save(update_fields=["ai_status"])
    schedule_for_message(message)
    run2 = AnalysisRun.objects.filter(user=user).order_by("-id").first()
    assert run2.status == AnalysisRun.Status.PENDING
    auth_client.post(f"{AUTH}/{auth_id}/pause", {"reason": "暂停"}, format="json")
    run2.refresh_from_db()
    assert run2.status == AnalysisRun.Status.FAILED
    assert run2.error_code == "CONVERSATION_PERMISSION_DENIED"
    result2 = run_analysis(run2, client=FakeLLMClient(responses=[_llm_payload([message.id])]))
    assert result2.status == AnalysisRun.Status.FAILED


@pytest.mark.django_db
def test_revoke_during_model_call_discards_results(auth_client, user):
    synced = _sync(auth_client, [{"conversation_id": "cid-1", "name": "群"}]).json()
    auth_id = synced["authorizations"][0]["id"]
    auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"upload_enabled": True, "ai_analysis_enabled": True},
        format="json",
    )
    auth_client.post(INGEST, {"source": "dingtalk", "items": [_ingest_item()]}, format="json")
    message = ExternalMessage.objects.get()
    run = claim_next_run()

    auth = ConversationAuthorization.objects.get(user=user, id=auth_id)

    class RevokingLLM(FakeLLMClient):
        def chat(self, messages, *, temperature=None, max_tokens=None, json_mode=False):
            auth.status = ConversationAuthorization.Status.REVOKED
            auth.collection_enabled = False
            auth.upload_enabled = False
            auth.ai_analysis_enabled = False
            auth.save()
            return super().chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
            )

    fake = RevokingLLM(responses=[_llm_payload([message.id])])
    result = run_analysis(run, client=fake)
    assert len(fake.calls) == 1
    assert result.status == AnalysisRun.Status.FAILED
    assert result.error_code == "CONVERSATION_PERMISSION_DENIED"
    assert AIInsight.objects.count() == 0
    assert TaskCandidate.objects.count() == 0
    assert EvidenceReference.objects.count() == 0
    message.refresh_from_db()
    assert message.ai_status == ExternalMessage.AIStatus.PENDING


@pytest.mark.django_db
def test_unavailable_conversation_blocks_permissions(auth_client, user):
    synced = _sync(
        auth_client,
        [{"conversation_id": "cid-1", "name": "群"}],
    ).json()
    auth_id = synced["authorizations"][0]["id"]
    auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"upload_enabled": True, "ai_analysis_enabled": True},
        format="json",
    )
    # Conversation disappears from DWS list -> unavailable; permissions false.
    missing = _sync(auth_client, [], complete=True).json()
    assert missing["authorizations"][0]["status"] == "unavailable"
    assert missing["authorizations"][0]["effective_collection"] is False
    assert missing["authorizations"][0]["effective_upload"] is False
    assert missing["authorizations"][0]["effective_ai_analysis"] is False
    rejected = auth_client.post(
        INGEST, {"source": "dingtalk", "items": [_ingest_item()]}, format="json"
    ).json()
    assert rejected["results"][0]["error_code"] == "CONVERSATION_UNAUTHORIZED"
    status = auth_client.get(f"{AUTH}?status=unavailable").json()
    assert status["count"] == 1


@pytest.mark.django_db
def test_non_conversation_sources_keep_working_without_conversation_auth(auth_client, user):
    response = auth_client.post(
        INGEST,
        {
            "source": "android_notification",
            "items": [_ingest_item(conversation_id="", content="通知：明天提交报告")],
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["results"][0]["status"] == "created"
    # Notification messages are not blocked by the DingTalk authorization layer.
    message = ExternalMessage.objects.get(user=user)
    assert schedule_for_message(message) is not None


@pytest.mark.django_db
def test_observability_reports_permission_analysis_and_task_metrics(auth_client, other_auth_client, user):
    synced = _sync(
        auth_client,
        [
            {"conversation_id": "cid-1", "name": "群1"},
            {"conversation_id": "cid-2", "name": "群2"},
        ],
    ).json()
    by_id = {r["conversation_id"]: r for r in synced["authorizations"]}
    auth_client.post(
        f"{AUTH}/{by_id['cid-1']['id']}/grant",
        {"upload_enabled": True, "ai_analysis_enabled": True},
        format="json",
    )
    auth_client.post(f"{AUTH}/{by_id['cid-2']['id']}/grant", {}, format="json")
    auth_client.post(f"{AUTH}/{by_id['cid-2']['id']}/pause", {}, format="json")
    auth_client.post(INGEST, {"source": "dingtalk", "items": [_ingest_item()]}, format="json")
    message = ExternalMessage.objects.get(user=user)
    run = claim_next_run()
    result = run_analysis(run, client=FakeLLMClient(responses=[_llm_payload([message.id])]))
    assert result.status == AnalysisRun.Status.SUCCEEDED
    candidate = TaskCandidate.objects.get(user=user)
    auth_client.post(f"{CANDIDATES}/{candidate.id}/accept", {}, format="json")

    response = auth_client.get("/api/v1/messages/intelligence/observability")
    assert response.status_code == 200
    body = response.json()
    assert body["authorizations"]["total"] == 2
    assert body["authorizations"]["authorized"] == 1
    assert body["authorizations"]["paused"] == 1
    assert body["authorizations"]["effective_collection"] == 1
    assert body["authorizations"]["effective_upload"] == 1
    assert body["authorizations"]["effective_ai_analysis"] == 1
    assert body["analysis_runs"]["succeeded"] == 1
    assert body["analysis_runs"]["success_rate"] == 1.0
    assert body["task_candidates"]["accepted"] == 1
    assert body["task_candidates"]["acceptance_rate"] == 1.0
    assert body["messages"]["total"] == 1
    # No message content or secrets in metrics.
    assert "明天提交报告" not in json.dumps(body, ensure_ascii=False)
    assert "password" not in json.dumps(body, ensure_ascii=False).lower()

    other = other_auth_client.get("/api/v1/messages/intelligence/observability").json()
    assert other["authorizations"]["total"] == 0
    assert other["analysis_runs"]["total"] == 0
    assert other["messages"]["total"] == 0


@pytest.mark.django_db
def test_migration_preflight_command_is_readonly_and_reports_state():
    from io import StringIO

    from django.core.management import call_command

    out = StringIO()
    call_command("migration_preflight", stdout=out)
    report = json.loads(out.getvalue())
    assert report["pending_count"] == len(report["pending_migrations"])
    assert "backup_required_before_migrate" in report
    assert "password" not in json.dumps(report).lower()
    assert report["database"]["name"]


@pytest.mark.parametrize(
    "collection,upload,ai,effective",
    [
        (False, False, False, (False, False, False)),
        (True, False, False, (True, False, False)),
        (True, True, False, (True, True, False)),
        (True, True, True, (True, True, True)),
    ],
)
@pytest.mark.django_db
def test_legal_permission_combinations_enforced_end_to_end(
    auth_client, collection, upload, ai, effective
):
    synced = _sync(auth_client, [{"conversation_id": "cid-matrix", "name": "矩阵群"}]).json()
    auth_id = synced["authorizations"][0]["id"]
    response = auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {
            "collection_enabled": collection,
            "upload_enabled": upload,
            "ai_analysis_enabled": ai,
        },
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "authorized"
    assert body["effective_collection"] is effective[0]
    assert body["effective_upload"] is effective[1]
    assert body["effective_ai_analysis"] is effective[2]

    ing = auth_client.post(
        INGEST,
        {"source": "dingtalk", "items": [_ingest_item(conversation_id="cid-matrix")]},
        format="json",
    ).json()["results"][0]
    if effective[1]:
        assert ing["status"] == "created"
    else:
        assert ing["status"] == "rejected"
        assert ing["error_code"] == "CONVERSATION_UNAUTHORIZED"

    trigger = auth_client.post(
        RUNS,
        {"conversation_id": "cid-matrix", "source": "dingtalk"},
        format="json",
    )
    if effective[2]:
        assert trigger.status_code in (200, 202)
    else:
        assert trigger.status_code == 403
        assert trigger.json()["error"]["code"] == "CONVERSATION_PERMISSION_DENIED"


@pytest.mark.parametrize(
    "collection,upload,ai",
    [
        (False, True, False),
        (False, True, True),
        (False, False, True),
        (True, False, True),
    ],
)
@pytest.mark.django_db
def test_invalid_permission_combinations_rejected(auth_client, collection, upload, ai):
    synced = _sync(auth_client, [{"conversation_id": "cid-invalid", "name": "群"}]).json()
    auth_id = synced["authorizations"][0]["id"]
    response = auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {
            "collection_enabled": collection,
            "upload_enabled": upload,
            "ai_analysis_enabled": ai,
        },
        format="json",
    )
    assert response.status_code == 400
    row = ConversationAuthorization.objects.get(id=auth_id)
    assert row.status == ConversationAuthorization.Status.UNAUTHORIZED
    assert not row.upload_enabled and not row.ai_analysis_enabled


@pytest.mark.parametrize(
    "active_status",
    [
        AnalysisRun.Status.PENDING,
        AnalysisRun.Status.PROCESSING,
        AnalysisRun.Status.RETRY_WAITING,
    ],
)
@pytest.mark.django_db
def test_revoke_cancels_every_active_status_and_blocks_rescheduling(
    auth_client, user, active_status
):
    synced = _sync(auth_client, [{"conversation_id": "cid-active", "name": "群"}]).json()
    auth_id = synced["authorizations"][0]["id"]
    auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"upload_enabled": True, "ai_analysis_enabled": True},
        format="json",
    )
    auth_client.post(
        INGEST,
        {"source": "dingtalk", "items": [_ingest_item(conversation_id="cid-active")]},
        format="json",
    )
    message = ExternalMessage.objects.get(user=user, conversation_id="cid-active")
    run = schedule_for_message(message)
    assert run is not None
    run.status = active_status
    run.save(update_fields=["status", "updated_at"])

    auth_client.post(f"{AUTH}/{auth_id}/revoke", {"reason": "撤销"}, format="json")
    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.FAILED
    assert run.error_code == "CONVERSATION_PERMISSION_DENIED"

    # Revoked conversations cannot create new schedules through any path.
    before = AnalysisRun.objects.filter(user=user).count()
    assert schedule_for_message(message) is None
    contexts = list(ConversationContext.objects.filter(user=user, conversation_id="cid-active"))
    assert contexts
    assert schedule_analysis(user, source_kind="dingtalk", conversation_id="cid-active") == []
    assert schedule_run_for_context(contexts[0]) is None
    assert AnalysisRun.objects.filter(user=user).count() == before
    fake = FakeLLMClient(responses=[_llm_payload([message.id])])
    assert run_analysis(run, client=fake).status == AnalysisRun.Status.FAILED
    assert fake.calls == []


@pytest.mark.django_db
def test_pause_blocks_trigger_and_resume_restores(auth_client):
    synced = _sync(auth_client, [{"conversation_id": "cid-pause", "name": "群"}]).json()
    auth_id = synced["authorizations"][0]["id"]
    auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"upload_enabled": True, "ai_analysis_enabled": True},
        format="json",
    )
    auth_client.post(
        INGEST,
        {"source": "dingtalk", "items": [_ingest_item(conversation_id="cid-pause")]},
        format="json",
    )
    paused = auth_client.post(f"{AUTH}/{auth_id}/pause", {"reason": "暂停"}, format="json")
    assert paused.status_code == 200
    assert paused.json()["effective_ai_analysis"] is False
    trigger = auth_client.post(
        RUNS, {"conversation_id": "cid-pause", "source": "dingtalk"}, format="json"
    )
    assert trigger.status_code == 403
    resumed = auth_client.post(f"{AUTH}/{auth_id}/resume", {"reason": "恢复"}, format="json")
    assert resumed.status_code == 200
    assert resumed.json()["effective_ai_analysis"] is True
    trigger2 = auth_client.post(
        RUNS, {"conversation_id": "cid-pause", "source": "dingtalk"}, format="json"
    )
    assert trigger2.status_code == 202
    assert AnalysisRun.objects.filter(
        conversation_id="cid-pause", status=AnalysisRun.Status.PENDING
    ).count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_revoke_blocks_inflight_ingest_under_row_lock(auth_client, user):
    import threading

    from django.db import connection as thread_connection, transaction as db_transaction

    from apps.external_messages import services

    synced = _sync(auth_client, [{"conversation_id": "cid-race", "name": "并发群"}]).json()
    auth_id = synced["authorizations"][0]["id"]
    auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"upload_enabled": True, "ai_analysis_enabled": True},
        format="json",
    )
    source = services.get_or_create_source(user, "dingtalk")
    item = _ingest_item(conversation_id="cid-race", external_id="dws:race-1")
    result = {}

    def worker():
        try:
            result["value"] = services.ingest_item(user, source, item)
        finally:
            thread_connection.close()

    with db_transaction.atomic():
        ConversationAuthorization.objects.select_for_update().get(id=auth_id)
        thread = threading.Thread(target=worker)
        thread.start()
        ConversationAuthorization.objects.filter(id=auth_id).update(
            status=ConversationAuthorization.Status.REVOKED,
            collection_enabled=False,
            upload_enabled=False,
            ai_analysis_enabled=False,
        )
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert result["value"] == ("rejected", None, "CONVERSATION_UNAUTHORIZED")
    assert not ExternalMessage.objects.filter(conversation_id="cid-race").exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_revoke_blocks_inflight_scheduler_under_row_lock(auth_client, user):
    import threading

    from django.db import connection as thread_connection, transaction as db_transaction

    synced = _sync(auth_client, [{"conversation_id": "cid-sched-race", "name": "调度群"}]).json()
    auth_id = synced["authorizations"][0]["id"]
    auth_client.post(
        f"{AUTH}/{auth_id}/grant",
        {"upload_enabled": True, "ai_analysis_enabled": False},
        format="json",
    )
    auth_client.post(
        INGEST,
        {"source": "dingtalk", "items": [_ingest_item(conversation_id="cid-sched-race")]},
        format="json",
    )
    message = ExternalMessage.objects.get(user=user, conversation_id="cid-sched-race")
    from apps.external_messages.m7.scheduler import get_or_create_context

    context = get_or_create_context(message)
    result = {}

    def worker():
        try:
            result["runs"] = schedule_analysis(
                user, source_kind="dingtalk", conversation_id="cid-sched-race"
            )
        finally:
            thread_connection.close()

    with db_transaction.atomic():
        auth = ConversationAuthorization.objects.select_for_update().get(id=auth_id)
        thread = threading.Thread(target=worker)
        thread.start()
        auth.status = ConversationAuthorization.Status.REVOKED
        auth.collection_enabled = False
        auth.upload_enabled = False
        auth.ai_analysis_enabled = False
        auth.save()
        assert context.pk
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert result["runs"] == []
    assert not AnalysisRun.objects.filter(conversation_id="cid-sched-race").exists()
