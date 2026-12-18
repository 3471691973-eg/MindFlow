from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from datetime import timedelta

import pytest
from django.db import connection as django_connection
from django.utils import timezone

from apps.agent import planner as planner_module
from apps.agent import runtime
from apps.agent.runtime import runtime as runtime_mod
from apps.agent.management.commands.run_agent_worker import process_job
from apps.agent.models import AgentJob, AgentRun, AgentStep, ToolExecution
from apps.agent.runtime.jobs import claim_job, enqueue_run_job
from apps.agent.tools.errors import ToolError
from apps.agent.tools.executor import run_tool_handler
from apps.agent.tools.registry import get_tool, sync_tool_definitions
from apps.tasks.models import Task
from tests.agent.conftest import grant_tool, plan_payload, step
from tests.fakes import FakeLLMClient


@pytest.mark.django_db(transaction=True)
def test_concurrent_workers_claim_same_job_only_once(user):
    run, _ = runtime.create_run(user, goal="并发领取测试")
    job = AgentJob.objects.get(agent_run=run)
    results: list[tuple[str, int | None]] = []
    barrier = threading.Barrier(2)

    def worker(worker_id: str):
        try:
            barrier.wait(timeout=5)
            claimed = claim_job(worker_id)
            results.append((worker_id, claimed.id if claimed else None))
        finally:
            django_connection.close()

    threads = [threading.Thread(target=worker, args=(f"w-{i}",)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert all(not t.is_alive() for t in threads)
    claimed_ids = [jid for _, jid in results if jid is not None]
    assert claimed_ids == [job.id]
    job.refresh_from_db()
    assert job.status == AgentJob.Status.RUNNING
    assert job.attempts == 1


@pytest.mark.django_db
def test_duplicate_enqueue_coalesces_and_worker_failure_exhaustion(user, monkeypatch):
    run, _ = runtime.create_run(user, goal="重复入队测试")
    job = AgentJob.objects.get(agent_run=run)
    duplicate = enqueue_run_job(run)
    assert duplicate.id == job.id
    assert AgentJob.objects.filter(agent_run=run).count() == 1
    claimed = claim_job("w1")
    assert claimed is not None and claimed.id == job.id
    AgentJob.objects.filter(pk=job.id).update(max_attempts=1)
    claimed.refresh_from_db()

    def boom(*args, **kwargs):
        raise RuntimeError("simulated worker failure")

    monkeypatch.setattr(runtime_mod, "advance_run", boom)
    outcome = process_job(claimed, "w1")
    assert outcome == "failed"
    job.refresh_from_db()
    run.refresh_from_db()
    assert job.status == AgentJob.Status.FAILED
    assert "worker_error:RuntimeError" in job.last_error
    assert run.status == AgentRun.Status.FAILED
    assert run.error["code"] == "AGENT_WORKER_ERROR"


@pytest.mark.django_db
def test_worker_crash_after_document_side_effect_recovers_idempotently(
    user, project, workspace_root, workspace_demo, agent_policy, monkeypatch
):
    grant_tool(user, "document.create", workspaces=["demo"], max_risk="L1")
    plan = plan_payload(
        [
            step(
                "create_doc",
                "document.create",
                {"workspace": "demo", "path": "docs/crash.md", "content": "# Crash Window\n"},
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            )
        ]
    )
    run, _ = runtime.create_run(user, goal="崩溃窗口文档测试")
    original = runtime_mod._record_step_result
    calls = {"n": 0}

    def crash_once(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("simulated crash after side effect")
        return original(*args, **kwargs)

    monkeypatch.setattr(runtime_mod, "_record_step_result", crash_once)
    with pytest.raises(RuntimeError):
        runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[plan]))
    # Real side effect happened; DB still says RUNNING.
    doc = workspace_demo / "docs" / "crash.md"
    assert doc.read_text(encoding="utf-8") == "# Crash Window\n"
    execution = ToolExecution.objects.get(agent_run=run)
    assert execution.status == ToolExecution.Status.RUNNING
    assert AgentStep.objects.get(agent_run=run).status == AgentStep.Status.RUNNING

    monkeypatch.setattr(runtime_mod, "_record_step_result", original)
    result = runtime.advance_run(run.id)
    assert result.status == AgentRun.Status.COMPLETED, result.error
    assert doc.read_text(encoding="utf-8") == "# Crash Window\n"
    execution.refresh_from_db()
    assert execution.status == ToolExecution.Status.SUCCEEDED
    assert execution.attempts == 2
    assert ToolExecution.objects.filter(agent_run=run).count() == 1
    assert execution.output_redacted.get("idempotent") is True


@pytest.mark.django_db
def test_worker_crash_after_task_side_effect_recovers_without_duplicate_task(
    user, project, workspace_root, agent_policy, monkeypatch
):
    agent_policy.autonomy_mode = "autonomous"
    agent_policy.save(update_fields=["autonomy_mode"])
    grant_tool(user, "task.create", projects=[project], max_risk="L2")
    plan = plan_payload(
        [
            step(
                "create_task",
                "task.create",
                {"title": "崩溃窗口任务", "project_id": project.id, "priority": "high"},
                criteria=[{"type": "non_empty", "field": "task"}],
            )
        ]
    )
    run, _ = runtime.create_run(user, goal="崩溃窗口任务测试", autonomy_mode="autonomous")
    original = runtime_mod._record_step_result
    calls = {"n": 0}

    def crash_once(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("simulated crash after task creation")
        return original(*args, **kwargs)

    monkeypatch.setattr(runtime_mod, "_record_step_result", crash_once)
    with pytest.raises(RuntimeError):
        runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[plan]))
    assert Task.objects.filter(user=user, title="崩溃窗口任务").count() == 1
    task_id = Task.objects.get(user=user, title="崩溃窗口任务").id

    monkeypatch.setattr(runtime_mod, "_record_step_result", original)
    result = runtime.advance_run(run.id)
    assert result.status == AgentRun.Status.COMPLETED, result.error
    assert Task.objects.filter(user=user, title="崩溃窗口任务").count() == 1
    assert Task.objects.get(user=user, title="崩溃窗口任务").id == task_id
    execution = ToolExecution.objects.get(agent_run=run)
    assert execution.attempts == 2
    assert execution.output_redacted.get("idempotent") is True


@pytest.mark.django_db(transaction=True)
def test_worker_heartbeat_prevents_lease_loss_during_slow_tool(
    user, project, workspace_root, workspace_demo, agent_policy, settings, monkeypatch
):
    settings.AGENT_JOB_LEASE_SECONDS = 1
    settings.AGENT_TEST_COMMANDS = {
        **settings.AGENT_TEST_COMMANDS,
        "slow_heartbeat": {
            "label": "slow heartbeat",
            "argv": [sys.executable, "-c", "import time; time.sleep(2.2); print('OK')"],
            "timeout_seconds": 10,
        },
    }
    grant_tool(user, "test.run_registered", workspaces=["demo"], max_risk="L1")
    plan = plan_payload(
        [
            step(
                "slow",
                "test.run_registered",
                {"workspace": "demo", "command_id": "slow_heartbeat"},
                criteria=[{"type": "exit_code", "equals": 0}, {"type": "output_contains", "value": "OK"}],
            )
        ]
    )
    fake = FakeLLMClient(responses=[plan])
    monkeypatch.setattr(planner_module, "get_llm_client", lambda: fake)
    run, _ = runtime.create_run(user, goal="心跳租约测试")
    job = AgentJob.objects.get(agent_run=run)
    claimed = claim_job("heartbeat-worker", lease_seconds=1)
    assert claimed is not None and claimed.id == job.id
    result_holder: dict = {}

    def worker():
        try:
            result_holder["outcome"] = process_job(claimed, "heartbeat-worker")
        finally:
            django_connection.close()

    thread = threading.Thread(target=worker)
    thread.start()
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        if ToolExecution.objects.filter(agent_run=run, status=ToolExecution.Status.RUNNING).exists():
            break
        time.sleep(0.05)
    # Wait past initial 1s lease while tool is still running (2.2s) and verify no other claim.
    time.sleep(1.1)
    other = claim_job("other-worker")
    assert other is None
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert result_holder.get("outcome") == "succeeded"
    run.refresh_from_db()
    job.refresh_from_db()
    assert run.status == AgentRun.Status.COMPLETED
    assert job.status == AgentJob.Status.SUCCEEDED


@pytest.mark.django_db(transaction=True)
def test_stale_worker_fenced_after_lease_stolen(
    user, project, workspace_root, workspace_demo, agent_policy, settings
):
    settings.AGENT_TEST_COMMANDS = {
        **settings.AGENT_TEST_COMMANDS,
        "slow_fence": {
            "label": "slow fence",
            "argv": [sys.executable, "-c", "import time; time.sleep(1.0); print('OK')"],
            "timeout_seconds": 10,
        },
    }
    grant_tool(user, "test.run_registered", workspaces=["demo"], max_risk="L1")
    plan = plan_payload(
        [
            step(
                "slow",
                "test.run_registered",
                {"workspace": "demo", "command_id": "slow_fence"},
                criteria=[{"type": "exit_code", "equals": 0}],
            )
        ]
    )
    run, _ = runtime.create_run(user, goal="租约 fencing 测试")
    job = AgentJob.objects.get(agent_run=run)
    claimed = claim_job("worker-a", lease_seconds=30)
    assert claimed is not None
    fake = FakeLLMClient(responses=[plan])
    result_holder: dict = {}

    def worker():
        try:
            result_holder["run"] = runtime.advance_run(
                run.id, worker_id="worker-a", llm_client=fake
            )
        finally:
            django_connection.close()

    thread = threading.Thread(target=worker)
    thread.start()
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        if ToolExecution.objects.filter(agent_run=run, status=ToolExecution.Status.RUNNING).exists():
            break
        time.sleep(0.05)
    # Simulate lease stolen by another worker while tool is executing.
    AgentJob.objects.filter(pk=job.id).update(
        lease_owner="worker-b",
        lease_expires_at=timezone.now() + timedelta(seconds=60),
    )
    thread.join(timeout=10)
    assert not thread.is_alive()
    run.refresh_from_db()
    execution = ToolExecution.objects.get(agent_run=run)
    # Stale worker must not mark result success; recovery is left for new lease owner.
    assert run.status == AgentRun.Status.RUNNING
    assert execution.status == ToolExecution.Status.RUNNING
    result = runtime.advance_run(run.id, worker_id="worker-b")
    assert result.status == AgentRun.Status.COMPLETED, result.error
    execution.refresh_from_db()
    assert execution.attempts == 2
    assert execution.status == ToolExecution.Status.SUCCEEDED


@pytest.mark.django_db
def test_subprocess_environment_sanitized_and_tree_killed(
    user, project, workspace_root, workspace_demo, settings, monkeypatch
):
    settings.AGENT_TEST_COMMANDS = {
        **settings.AGENT_TEST_COMMANDS,
        "env_probe": {
            "label": "env probe",
            "argv": [
                sys.executable,
                "-c",
                "import os; print('SECRET=' + os.environ.get('M8_TEST_SECRET', '')); "
                "print('HOME=' + os.environ.get('HOME', '')); print('CWD=' + os.getcwd())",
            ],
            "timeout_seconds": 10,
        },
        "tree_parent": {
            "label": "tree parent",
            "argv": [
                sys.executable,
                "-c",
                "import subprocess,sys,time;"
                "subprocess.Popen([sys.executable,'-c',"
                "\"import time,pathlib; time.sleep(2.0); pathlib.Path('tree_child.txt').write_text('x')\"]);"
                "time.sleep(5)",
            ],
            "timeout_seconds": 10,
        },
    }
    monkeypatch.setenv("M8_TEST_SECRET", "TOP_SECRET_VALUE")
    sync_tool_definitions()
    run, _ = runtime.create_run(user, goal="env test")
    from apps.agent.models import AgentPlan, AgentStep

    plan = AgentPlan.objects.create(agent_run=run, version=1, goal_summary="env")
    step_obj = AgentStep.objects.create(
        agent_run=run, plan=plan, step_key="s1", sequence=1, title="env", tool_name="test.run_registered"
    )
    ctx = {
        "user": user,
        "run": run,
        "step": step_obj,
        "execution": None,
        "allowed_projects": [project.id],
        "allowed_workspaces": ["demo"],
        "timeout_seconds": 10,
        "max_output_bytes": 4096,
        "cancel_check": None,
    }
    tool = get_tool("test.run_registered")
    result = run_tool_handler(
        tool, {"workspace": "demo", "command_id": "env_probe"}, ctx
    )
    output = result["output"]
    assert "TOP_SECRET_VALUE" not in output
    assert "SECRET=\n" in output or "SECRET=\r\n" in output
    assert "mindflow-agent-exec-" in output
    real_home = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
    for line in output.splitlines():
        if line.startswith("HOME="):
            assert line[len("HOME="):] != real_home
        if line.startswith("CWD="):
            assert os.path.normcase(os.path.realpath(line[len("CWD="):])) == os.path.normcase(
                os.path.realpath(str(workspace_demo))
            )

    # Process tree cancellation: grandchild must be terminated too.
    cancel = threading.Event()
    outcome: dict = {}
    ctx_tree = {**ctx, "cancel_check": lambda: cancel.is_set()}

    def run_tree():
        try:
            run_tool_handler(tool, {"workspace": "demo", "command_id": "tree_parent"}, ctx_tree)
        except ToolError as exc:
            outcome["code"] = exc.code

    thread = threading.Thread(target=run_tree)
    thread.start()
    time.sleep(0.4)
    cancel.set()
    thread.join(timeout=8)
    assert not thread.is_alive()
    assert outcome.get("code") == "TOOL_CANCELLED"
    time.sleep(2.1)
    assert not (workspace_demo / "tree_child.txt").exists()


@pytest.mark.django_db(transaction=True)
def test_kill_switch_terminates_running_subprocess_and_cancels_run(
    user, project, workspace_root, workspace_demo, agent_policy, settings
):
    settings.AGENT_TEST_COMMANDS = {
        **settings.AGENT_TEST_COMMANDS,
        "slow_kill": {
            "label": "slow kill switch",
            "argv": [
                sys.executable,
                "-c",
                "import time, pathlib; time.sleep(5); pathlib.Path('kill_done.txt').write_text('x')",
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
                {"workspace": "demo", "command_id": "slow_kill"},
                criteria=[{"type": "exit_code", "equals": 0}],
            )
        ]
    )
    run, _ = runtime.create_run(user, goal="Kill Switch 终止进程")
    fake = FakeLLMClient(responses=[plan])

    def worker():
        try:
            runtime.advance_run(run.id, worker_id="", llm_client=fake)
        finally:
            django_connection.close()

    thread = threading.Thread(target=worker)
    thread.start()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if ToolExecution.objects.filter(agent_run=run, status=ToolExecution.Status.RUNNING).exists():
            break
        time.sleep(0.05)
    runtime.kill_switch(user, enabled=True, reason="紧急停止测试")
    thread.join(timeout=10)
    assert not thread.is_alive()
    run.refresh_from_db()
    assert run.status == AgentRun.Status.CANCELLED
    assert run.error["code"] == "KILL_SWITCH"
    execution = ToolExecution.objects.get(agent_run=run)
    assert execution.status == ToolExecution.Status.CANCELLED
    assert not (workspace_demo / "kill_done.txt").exists()
    # Disabled policy blocks new runs until switch turned off.
    agent_policy.refresh_from_db()
    assert agent_policy.kill_switch is True
