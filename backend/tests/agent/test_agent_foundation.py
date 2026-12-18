from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.agent import runtime
from apps.agent.models import (
    AgentJob,
    AgentPlan,
    AgentRun,
    AgentStep,
    ToolDefinition,
)
from apps.agent.policies import can_execute, ensure_policy
from apps.agent.runtime.jobs import (
    claim_job,
    finish_job,
    heartbeat_job,
    recover_expired_jobs,
)
from apps.agent.runtime.state_machine import transition_run, transition_step
from apps.agent.tools.registry import sync_tool_definitions
from apps.common.exceptions import AppError
from tests.agent.conftest import grant_tool, plan_payload, step
from tests.fakes import FakeLLMClient

RUNS = "/api/v1/agent/runs"
TOOLS = "/api/v1/agent/tools"
GRANTS = "/api/v1/agent/tool-grants"
POLICY = "/api/v1/agent/policy"


@pytest.mark.django_db
def test_create_get_list_and_idempotency_and_cross_user_isolation(
    auth_client, other_auth_client, user
):
    payload = {
        "goal": "整理项目文档",
        "budget": {"max_tool_calls": 5, "max_model_calls": 3},
        "idempotency_key": "idem-1",
    }
    first = auth_client.post(RUNS, payload, format="json")
    assert first.status_code == 201
    run_id = first.json()["id"]
    assert first.json()["status"] == "queued"
    assert first.json()["execution_budget"]["max_tool_calls"] == 5
    second = auth_client.post(RUNS, payload, format="json")
    assert second.status_code == 200
    assert second.json()["id"] == run_id
    assert AgentRun.objects.count() == 1
    assert AgentJob.objects.filter(agent_run_id=run_id).count() == 1

    detail = auth_client.get(f"{RUNS}/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["goal"] == "整理项目文档"
    listing = auth_client.get(RUNS).json()
    assert listing["count"] == 1
    assert other_auth_client.get(f"{RUNS}/{run_id}").status_code == 404
    assert other_auth_client.get(RUNS).json()["count"] == 0
    assert other_auth_client.post(f"{RUNS}/{run_id}/cancel").status_code == 404
    assert other_auth_client.get("/api/v1/agent/overview").json()["active_runs"] == 0


@pytest.mark.django_db
def test_state_machine_rejects_illegal_transitions(user):
    ensure_policy(user)
    run, _ = runtime.create_run(user, goal="状态机测试")
    with pytest.raises(AppError) as exc:
        transition_run(run, AgentRun.Status.COMPLETED)
    assert exc.value.code == "AGENT_RUN_STATE_INVALID"
    plan = AgentPlan.objects.create(agent_run=run, version=1, goal_summary="x")
    agent_step = AgentStep(
        agent_run=run, plan=plan, step_key="s1", sequence=1, title="t"
    )
    with pytest.raises(AppError):
        transition_step(agent_step, AgentStep.Status.SUCCEEDED)
    with pytest.raises(AppError):
        transition_run(run, "bogus")


@pytest.mark.django_db
def test_policy_api_defaults_update_and_kill_switch(auth_client, user):
    get = auth_client.get(POLICY)
    assert get.status_code == 200
    body = get.json()
    assert body["autonomy_mode"] == "supervised"
    assert body["kill_switch"] is False
    assert body["version"] == 1
    patched = auth_client.patch(
        POLICY,
        {
            "autonomy_mode": "autonomous",
            "default_risk_policy": "approve_high",
            "max_tool_calls": 7,
            "allowed_workspaces": ["demo"],
        },
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["autonomy_mode"] == "autonomous"
    assert patched.json()["version"] == 2
    assert patched.json()["allowed_workspaces"] == ["demo"]
    bad = auth_client.patch(POLICY, {"allowed_workspaces": ["../bad"]}, format="json")
    assert bad.status_code == 400

    run, _ = runtime.create_run(user, goal="kill switch 目标")
    killed = auth_client.post(
        "/api/v1/agent/kill-switch", {"enabled": True, "reason": "测试"}, format="json"
    )
    assert killed.status_code == 200
    assert killed.json()["kill_switch"] is True
    run.refresh_from_db()
    assert run.status == AgentRun.Status.CANCELLED
    assert run.error["code"] == "KILL_SWITCH"
    blocked = auth_client.post(RUNS, {"goal": "新目标"}, format="json")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "AGENT_KILL_SWITCH"
    off = auth_client.post("/api/v1/agent/kill-switch", {"enabled": False}, format="json")
    assert off.status_code == 200
    assert off.json()["kill_switch"] is False
    created = auth_client.post(RUNS, {"goal": "恢复后新目标"}, format="json")
    assert created.status_code == 201


@pytest.mark.django_db
def test_tool_grant_default_deny_crud_scope_validation_and_revoke(auth_client, user, project):
    sync_tool_definitions()
    tool = ToolDefinition.objects.get(tool_name="project.get")
    decision = can_execute(user, tool, {"project_id": project.id})
    assert decision["denied"] is True
    assert "未授权" in decision["reason"]

    tools_resp = auth_client.get(TOOLS)
    assert tools_resp.status_code == 200
    assert any(row["tool_name"] == "project.get" for row in tools_resp.json()["results"])

    created = auth_client.post(
        GRANTS,
        {
            "tool_name": "project.get",
            "allowed_projects": [project.id],
            "max_risk_level": "L0",
        },
        format="json",
    )
    assert created.status_code == 201
    grant_id = created.json()["id"]
    assert created.json()["tool_name"] == "project.get"
    decision2 = can_execute(
        user, ToolDefinition.objects.get(tool_name="project.get"), {"project_id": project.id}
    )
    assert decision2["action"] == "allowed"

    other_project = project.__class__.objects.create(user=user, name="另一个项目")
    decision3 = can_execute(
        user, ToolDefinition.objects.get(tool_name="project.get"), {"project_id": other_project.id}
    )
    assert decision3["denied"] is True

    bad = auth_client.post(
        GRANTS,
        {"tool_name": "task.list", "allowed_projects": [999999]},
        format="json",
    )
    assert bad.status_code == 400
    patched = auth_client.patch(
        f"{GRANTS}/{grant_id}",
        {"allowed_projects": [project.id, other_project.id]},
        format="json",
    )
    assert patched.status_code == 200
    assert other_project.id in patched.json()["allowed_projects"]
    revoked = auth_client.post(f"{GRANTS}/{grant_id}/revoke", {"reason": "测试撤销"}, format="json")
    assert revoked.status_code == 200
    assert revoked.json()["enabled"] is False
    assert revoked.json()["revoked_at"] is not None
    decision4 = can_execute(
        user, ToolDefinition.objects.get(tool_name="project.get"), {"project_id": project.id}
    )
    assert decision4["denied"] is True
    assert (
        auth_client.patch(f"{GRANTS}/{grant_id}", {"enabled": True}, format="json").status_code
        == 409
    )
    another = auth_client.post(GRANTS, {"tool_name": "project.list"}, format="json")
    assert another.status_code == 201
    assert auth_client.get(f"{GRANTS}/{another.json()['id'] + 1000}").status_code == 404


@pytest.mark.django_db
def test_worker_job_claim_heartbeat_and_lease_recovery(user):
    run, _ = runtime.create_run(user, goal="队列测试")
    job = AgentJob.objects.filter(agent_run=run).first()
    claim = claim_job("worker-a")
    assert claim is not None and claim.id == job.id
    assert claim.status == AgentJob.Status.RUNNING
    assert claim.attempts == 1
    assert claim.lease_owner == "worker-a"
    assert claim_job("worker-b") is None
    heartbeat_job(claim.id, "worker-a")
    claim.refresh_from_db()
    assert claim.heartbeat_at is not None
    AgentJob.objects.filter(pk=claim.id).update(
        lease_expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert recover_expired_jobs() == 1
    claim.refresh_from_db()
    assert claim.status == AgentJob.Status.QUEUED
    reclaimed = claim_job("worker-b")
    assert reclaimed is not None
    assert reclaimed.id == claim.id
    assert reclaimed.attempts == 2
    finish_job(reclaimed, status=AgentJob.Status.SUCCEEDED)
    reclaimed.refresh_from_db()
    assert reclaimed.status == AgentJob.Status.SUCCEEDED


@pytest.mark.django_db
def test_cancel_prevents_planning_and_model_call(auth_client, user):
    run, _ = runtime.create_run(user, goal="取消测试")
    response = auth_client.post(f"{RUNS}/{run.id}/cancel", {"reason": "用户取消"}, format="json")
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert response.json()["cancelled_at"] is not None
    assert AgentJob.objects.filter(agent_run=run, status=AgentJob.Status.CANCELLED).exists()
    fake = FakeLLMClient(responses=[plan_payload([step("s1", "project.get", {"project_id": 1})])])
    result = runtime.advance_run(run.id, llm_client=fake)
    assert result.status == AgentRun.Status.CANCELLED
    assert fake.calls == []
    assert AgentPlan.objects.filter(agent_run=run).count() == 0
    run.status = AgentRun.Status.FAILED
    run.save(update_fields=["status"])
    assert auth_client.post(f"{RUNS}/{run.id}/cancel").status_code == 409


@pytest.mark.django_db
def test_pause_and_resume_run_with_plan(user, project, workspace_root, agent_policy):
    grant_tool(user, "project.read_overview", projects=[project])
    plan = plan_payload([step("s1", "project.read_overview", {"project_id": project.id})])
    run, _ = runtime.create_run(user, goal="暂停恢复测试")
    paused = runtime.pause_run(user, run.id)
    assert paused.status == AgentRun.Status.PAUSED
    resumed = runtime.resume_run(user, run.id)
    assert resumed.status == AgentRun.Status.QUEUED
    result = runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[plan]))
    assert result.status == AgentRun.Status.COMPLETED
    with pytest.raises(AppError):
        runtime.pause_run(user, run.id)
