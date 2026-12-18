from __future__ import annotations

import sys
import threading
import time
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import connection as django_connection
from django.utils import timezone

from apps.agent import planner as planner_module
from apps.agent import runtime
from apps.agent.models import (
    AgentJob,
    AgentRun,
    ToolExecution,
)
from apps.agent.policies import ensure_policy
from apps.projects.models import Project
from apps.tasks.models import Task
from tests.agent.conftest import grant_tool, plan_payload, step
from tests.fakes import FakeLLMClient

RUNS = "/api/v1/agent/runs"


@pytest.mark.django_db
def test_worker_command_processes_queued_run_and_apis_show_plan_events(
    auth_client, user, project, workspace_root, workspace_demo, agent_policy, monkeypatch
):
    grant_tool(user, "document.create", workspaces=["demo"], max_risk="L1")
    plan = plan_payload(
        [
            step(
                "s1",
                "document.create",
                {"workspace": "demo", "path": "docs/worker.md", "content": "# Worker\n"},
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            )
        ]
    )
    fake = FakeLLMClient(responses=[plan])
    monkeypatch.setattr(planner_module, "get_llm_client", lambda: fake)
    created = auth_client.post(RUNS, {"goal": "Worker 执行文档创建"}, format="json")
    assert created.status_code == 201
    run_id = created.json()["id"]
    call_command("run_agent_worker", "--once", "--limit", "1", verbosity=0)
    run = AgentRun.objects.get(pk=run_id)
    assert run.status == AgentRun.Status.COMPLETED
    assert len(fake.calls) == 1
    job = AgentJob.objects.get(agent_run=run)
    assert job.status == AgentJob.Status.SUCCEEDED
    assert (workspace_demo / "docs" / "worker.md").read_text(encoding="utf-8") == "# Worker\n"
    plan_resp = auth_client.get(f"{RUNS}/{run_id}/plan").json()
    assert plan_resp["active"]["version"] == 1
    assert len(plan_resp["active"]["steps"]) == 1
    assert plan_resp["versions"][0]["version"] == 1
    events = auth_client.get(f"{RUNS}/{run_id}/events").json()
    assert events["count"] >= 5
    sequences = [e["sequence"] for e in events["results"]]
    assert sequences == sorted(sequences)
    executions = auth_client.get(f"{RUNS}/{run_id}/executions").json()
    assert executions["count"] == 1
    assert executions["results"][0]["status"] == "succeeded"


@pytest.mark.django_db
def test_worker_recovers_expired_lease_job_and_completes(
    user, project, workspace_root, agent_policy, monkeypatch
):
    grant_tool(user, "project.get", projects=[project])
    plan = plan_payload([step("s1", "project.get", {"project_id": project.id})])
    fake = FakeLLMClient(responses=[plan])
    monkeypatch.setattr(planner_module, "get_llm_client", lambda: fake)
    run, _ = runtime.create_run(user, goal="Worker 租约恢复")
    job = AgentJob.objects.get(agent_run=run)
    # Simulate another worker claiming then crashing.
    from apps.agent.runtime.jobs import claim_job

    claimed = claim_job("dead-worker")
    assert claimed.id == job.id
    AgentJob.objects.filter(pk=job.id).update(
        lease_expires_at=timezone.now() - timedelta(seconds=5)
    )
    call_command("run_agent_worker", "--once", "--limit", "1")
    job.refresh_from_db()
    run.refresh_from_db()
    assert job.status == AgentJob.Status.SUCCEEDED
    assert job.attempts == 2
    assert run.status == AgentRun.Status.COMPLETED


@pytest.mark.django_db
def test_proactive_triggers_condition_frequency_and_idempotency(
    user, project, workspace_root, agent_policy
):
    ensure_policy(user)
    agent_policy = ensure_policy(user)
    agent_policy.proactive_enabled = True
    agent_policy.save(update_fields=["proactive_enabled"])
    Task.objects.create(user=user, title="待办", project=project, status="todo")
    from apps.agent.models import AgentTrigger

    now = timezone.now()
    trigger = AgentTrigger.objects.create(
        owner=user,
        name="任务状态触发",
        goal="检查任务进展",
        condition_type="task_status_exists",
        condition_json={"project_id": project.id, "status": "todo"},
        interval_seconds=3600,
        enabled=True,
        next_run_at=now - timedelta(seconds=1),
    )
    skipped = AgentTrigger.objects.create(
        owner=user,
        name="条件不满足",
        goal="不应触发",
        condition_type="task_status_exists",
        condition_json={"project_id": project.id, "status": "done"},
        interval_seconds=3600,
        enabled=True,
        next_run_at=now - timedelta(seconds=1),
    )
    call_command("run_agent_triggers", "--once")
    runs = list(AgentRun.objects.filter(owner=user))
    assert len(runs) == 1
    assert runs[0].goal == "检查任务进展"
    assert runs[0].trigger == "proactive"
    assert AgentJob.objects.filter(agent_run=runs[0], status="queued").exists()
    trigger.refresh_from_db()
    skipped.refresh_from_db()
    assert trigger.last_run_id == runs[0].id
    assert trigger.next_run_at > now
    assert skipped.last_run_id is None
    assert skipped.next_run_at > now
    # Same window again (simulate next_run forced back) must not duplicate run.
    AgentTrigger.objects.filter(pk=trigger.pk).update(next_run_at=now - timedelta(seconds=1))
    call_command("run_agent_triggers", "--once")
    assert AgentRun.objects.filter(owner=user).count() == 1
    # Disabled proactive policy blocks triggers.
    agent_policy.proactive_enabled = False
    agent_policy.save(update_fields=["proactive_enabled"])
    AgentTrigger.objects.filter(pk=trigger.pk).update(next_run_at=now - timedelta(seconds=1))
    call_command("run_agent_triggers", "--once")
    assert AgentRun.objects.filter(owner=user).count() == 1


@pytest.mark.django_db(transaction=True)
def test_cancel_while_tool_process_running_terminates_it(
    user, project, workspace_root, workspace_demo, agent_policy, settings
):
    settings.AGENT_TEST_COMMANDS = {
        **settings.AGENT_TEST_COMMANDS,
        "slow_cancel": {
            "label": "slow cancel",
            "argv": [
                sys.executable,
                "-c",
                "import time, pathlib; time.sleep(5); pathlib.Path('slow_done.txt').write_text('x')",
            ],
            "timeout_seconds": 15,
        },
    }
    grant_tool(user, "test.run_registered", workspaces=["demo"], max_risk="L1")
    plan = plan_payload(
        [
            step(
                "slow",
                "test.run_registered",
                {"workspace": "demo", "command_id": "slow_cancel"},
                criteria=[{"type": "exit_code", "equals": 0}],
            )
        ]
    )
    run, _ = runtime.create_run(user, goal="取消运行中的工具")
    from apps.agent.runtime.jobs import claim_job

    claimed = claim_job("t1")
    assert claimed is not None and claimed.agent_run_id == run.id
    fake = FakeLLMClient(responses=[plan])
    result_holder = {}

    def worker():
        try:
            result_holder["run"] = runtime.advance_run(run.id, llm_client=fake, worker_id="t1")
        finally:
            django_connection.close()

    thread = threading.Thread(target=worker)
    thread.start()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if ToolExecution.objects.filter(agent_run=run, status=ToolExecution.Status.RUNNING).exists():
            break
        time.sleep(0.05)
    assert ToolExecution.objects.filter(agent_run=run).exists()
    runtime.cancel_run(user, run.id, reason="停止长命令")
    thread.join(timeout=10)
    assert not thread.is_alive()
    run.refresh_from_db()
    assert run.status == AgentRun.Status.CANCELLED
    execution = ToolExecution.objects.get(agent_run=run)
    assert execution.status == ToolExecution.Status.CANCELLED
    # Process was terminated before its sleep completed/wrote marker.
    assert not (workspace_demo / "slow_done.txt").exists()
