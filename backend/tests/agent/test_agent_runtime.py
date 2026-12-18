from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.agent import runtime
from apps.agent.models import (
    AgentEvent,
    AgentPlan,
    AgentRun,
    AgentStep,
    ToolExecution,
)
from apps.memory.models import MemoryEntry
from apps.tasks.models import Task
from tests.agent.conftest import grant_tool, plan_payload, step
from tests.fakes import FakeLLMClient


@pytest.mark.django_db
def test_e2e_project_status_and_document_creation(
    user, project, workspace_root, workspace_demo, agent_policy, grant_all_tools
):
    Task.objects.create(user=user, title="已有任务", project=project, status="todo")
    plan = plan_payload(
        [
            step("read_project", "project.read_overview", {"project_id": project.id}),
            step(
                "list_tasks",
                "task.list",
                {"project_id": project.id},
                deps=["read_project"],
                criteria=[{"type": "min_count", "field": "tasks", "value": 1}],
            ),
            step(
                "write_doc",
                "document.create",
                {
                    "workspace": "demo",
                    "path": "docs/progress.md",
                    "content": "# 开发进展\n\n- 已有任务待推进\n",
                },
                deps=["list_tasks"],
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            ),
            step(
                "verify_doc",
                "document.read",
                {"workspace": "demo", "path": "docs/progress.md"},
                deps=["write_doc"],
                criteria=[{"type": "output_contains", "value": "开发进展"}],
            ),
        ],
        goal_summary="整理项目进展并创建文档",
    )
    run, _ = runtime.create_run(user, goal="整理项目进展并创建文档", context_refs=[])
    result = runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[plan]))
    assert result.status == AgentRun.Status.COMPLETED
    assert result.result["steps_succeeded"] == 4
    assert result.plan_version == 1
    assert "开发进展" in (workspace_demo / "docs" / "progress.md").read_text(encoding="utf-8")
    events = list(AgentEvent.objects.filter(agent_run=run).order_by("sequence"))
    assert [e.sequence for e in events] == list(range(1, len(events) + 1))
    types = [e.event_type for e in events]
    for expected in ("run_created", "plan_created", "tool_started", "step_succeeded", "run_completed"):
        assert expected in types
    # Memory integration writes one concise experience via existing memory service.
    assert MemoryEntry.objects.filter(
        user=user, metadata__agent_run_id=run.id, text__startswith="Agent 已完成目标"
    ).exists()
    # Tool executions persisted with idempotency keys.
    assert ToolExecution.objects.filter(agent_run=run, status="succeeded").count() == 4


@pytest.mark.django_db
def test_e2e_whitelisted_test_execution_real_process(
    user, project, workspace_root, workspace_demo, agent_policy, grant_all_tools
):
    plan = plan_payload(
        [
            step("list_tests", "test.list_registered", {}, criteria=[{"type": "min_count", "field": "commands", "value": 1}]),
            step(
                "run_tests",
                "test.run_registered",
                {"workspace": "demo", "command_id": "workspace_unittest"},
                deps=["list_tests"],
                criteria=[{"type": "exit_code", "equals": 0}, {"type": "output_contains", "value": "OK"}],
            ),
        ]
    )
    run, _ = runtime.create_run(user, goal="运行已登记的后端测试")
    result = runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[plan]))
    assert result.status == AgentRun.Status.COMPLETED, result.error
    execution = ToolExecution.objects.get(agent_run=run, tool_definition__tool_name="test.run_registered")
    assert execution.status == ToolExecution.Status.SUCCEEDED
    assert execution.output_redacted["exit_code"] == 0
    assert "Ran 1 test" in execution.output_redacted["output"]
    assert execution.duration_ms >= 0


@pytest.mark.django_db
def test_failure_retry_recovers_without_duplicate_execution_rows(
    user, project, workspace_root, workspace_demo, agent_policy, grant_all_tools
):
    (workspace_demo / "tests" / "test_pass.py").unlink()
    (workspace_demo / "tests" / "test_flaky.py").write_text(
        "import pathlib, unittest\n"
        "MARKER = pathlib.Path(__file__).resolve().parent.parent / 'flaky_marker.txt'\n"
        "class FlakyTest(unittest.TestCase):\n"
        "    def test_retry_once(self):\n"
        "        if not MARKER.exists():\n"
        "            MARKER.write_text('1', encoding='utf-8')\n"
        "            self.fail('first attempt fails')\n"
        "        self.assertTrue(True)\n",
        encoding="utf-8",
    )
    plan = plan_payload(
        [
            step(
                "run_tests",
                "test.run_registered",
                {"workspace": "demo", "command_id": "workspace_unittest"},
                criteria=[{"type": "exit_code", "equals": 0}],
            )
        ]
    )
    run, _ = runtime.create_run(user, goal="失败后重试并恢复")
    result = runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[plan]))
    assert result.status == AgentRun.Status.COMPLETED, result.error
    agent_step = AgentStep.objects.get(agent_run=run)
    assert agent_step.retry_count == 1
    assert agent_step.status == AgentStep.Status.SUCCEEDED
    executions = list(ToolExecution.objects.filter(agent_run=run))
    assert len(executions) == 1
    assert executions[0].attempts == 2
    assert executions[0].status == ToolExecution.Status.SUCCEEDED
    assert (workspace_demo / "flaky_marker.txt").read_text(encoding="utf-8") == "1"
    assert result.budget_used["retries"] == 1
    assert AgentEvent.objects.filter(agent_run=run, event_type="step_retry").exists()


@pytest.mark.django_db
def test_failure_triggers_replan_without_repeating_succeeded_side_effect(
    user, project, workspace_root, workspace_demo, agent_policy, grant_all_tools
):
    draft = {
        "workspace": "demo",
        "path": "docs/a.md",
        "content": "# A\n",
    }
    initial = plan_payload(
        [
            step(
                "create_a",
                "document.create",
                draft,
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            ),
            step(
                "read_missing",
                "document.read",
                {"workspace": "demo", "path": "docs/missing.md"},
                deps=["create_a"],
            ),
        ]
    )
    duplicate_replan = plan_payload(
        [
            step(
                "again_a",
                "document.create",
                draft,
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            )
        ],
        goal_summary="重新规划",
    )
    fixed = plan_payload(
        [
            step(
                "create_b",
                "document.create",
                {"workspace": "demo", "path": "docs/b.md", "content": "# B\n"},
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            ),
            step(
                "read_b",
                "document.read",
                {"workspace": "demo", "path": "docs/b.md"},
                deps=["create_b"],
                criteria=[{"type": "output_contains", "value": "# B"}],
            ),
        ],
        goal_summary="重新规划后的计划",
    )
    fake = FakeLLMClient(responses=[initial, duplicate_replan, fixed])
    run, _ = runtime.create_run(user, goal="失败后重新规划")
    result = runtime.advance_run(run.id, llm_client=fake)
    assert result.status == AgentRun.Status.COMPLETED, result.error
    assert result.plan_version == 2
    assert result.replan_count == 1
    plans = list(AgentPlan.objects.filter(agent_run=run).order_by("version"))
    assert [p.version for p in plans] == [1, 2]
    assert plans[0].is_active is False and plans[1].is_active is True
    # Succeeded side-effect step was not re-executed; only created once.
    assert ToolExecution.objects.filter(
        agent_run=run, tool_definition__tool_name="document.create",
        input_redacted__path="docs/a.md",
    ).count() == 1
    assert (workspace_demo / "docs" / "a.md").read_text(encoding="utf-8") == "# A\n"
    assert (workspace_demo / "docs" / "b.md").read_text(encoding="utf-8") == "# B\n"
    assert len(fake.calls) == 3  # initial + invalid replan + repaired replan
    types = list(AgentEvent.objects.filter(agent_run=run).values_list("event_type", flat=True))
    assert "plan_replanned" in types and "step_retry" not in types


@pytest.mark.django_db
def test_budget_exhaustion_stops_before_second_tool(
    user, project, workspace_root, agent_policy
):
    grant_tool(user, "project.get", projects=[project])
    plan = plan_payload(
        [
            step("s1", "project.get", {"project_id": project.id}),
            step("s2", "project.get", {"project_id": project.id}),
        ]
    )
    run, _ = runtime.create_run(
        user, goal="预算终止", autonomy_mode="assist",
        budget={"max_tool_calls": 2, "max_model_calls": 2, "max_tokens": 5000, "max_execution_seconds": 60},
    )
    planned = runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[plan]))
    assert planned.status == AgentRun.Status.READY
    assert AgentPlan.objects.filter(agent_run=run).exists()
    # Simulate budget being consumed before execution continues.
    AgentRun.objects.filter(pk=run.id).update(
        status=AgentRun.Status.RUNNING,
        budget_used={"tool_calls": 2, "model_calls": 1, "tokens": 10, "retries": 0, "replans": 0},
    )
    result = runtime.advance_run(run.id)
    assert result.status == AgentRun.Status.FAILED
    assert result.error["code"] == "AGENT_BUDGET_EXCEEDED"
    assert ToolExecution.objects.filter(agent_run=run).count() == 0


@pytest.mark.django_db
def test_deadline_expired_stops_run(user, project, workspace_root, agent_policy):
    grant_tool(user, "project.get", projects=[project])
    run, _ = runtime.create_run(user, goal="截止时间测试")
    AgentRun.objects.filter(pk=run.id).update(
        deadline=timezone.now() - timedelta(seconds=1)
    )
    fake = FakeLLMClient(responses=[plan_payload([step("s1", "project.get", {"project_id": project.id})])])
    result = runtime.advance_run(run.id, llm_client=fake)
    assert result.status == AgentRun.Status.EXPIRED
    assert result.error["code"] == "AGENT_DEADLINE_EXCEEDED"
    assert fake.calls == []


@pytest.mark.django_db
def test_assist_mode_only_plans_and_does_not_execute(
    user, project, workspace_root, agent_policy
):
    grant_tool(user, "document.create", workspaces=["demo"], max_risk="L1")
    plan = plan_payload(
        [
            step(
                "s1",
                "document.create",
                {"workspace": "demo", "path": "docs/assist.md", "content": "x"},
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            )
        ]
    )
    run, _ = runtime.create_run(user, goal="仅规划模式", autonomy_mode="assist")
    result = runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[plan]))
    assert result.status == AgentRun.Status.READY
    assert AgentPlan.objects.filter(agent_run=run, is_active=True).exists()
    assert not (workspace_root / "demo" / "docs" / "assist.md").exists()
    assert ToolExecution.objects.filter(agent_run=run).count() == 0


@pytest.mark.django_db
def test_invalid_plan_fails_without_tool_execution(
    user, project, workspace_root, agent_policy
):
    grant_tool(user, "project.get", projects=[project])
    bad = plan_payload([step("s1", "shell.exec", {"cmd": "whoami"})])
    run, _ = runtime.create_run(user, goal="非法计划")
    fake = FakeLLMClient(responses=[bad, bad])
    result = runtime.advance_run(run.id, llm_client=fake)
    assert result.status == AgentRun.Status.FAILED
    assert result.error["code"] == "AGENT_PLAN_INVALID"
    assert "未知或未启用工具" in result.error["message"]
    assert ToolExecution.objects.filter(agent_run=run).count() == 0


@pytest.mark.django_db
def test_manual_replan_creates_new_version_and_keeps_old(
    user, project, workspace_root, agent_policy
):
    grant_tool(user, "project.get", projects=[project])
    grant_tool(user, "document.create", workspaces=["demo"], max_risk="L1")
    first = plan_payload([step("s1", "project.get", {"project_id": project.id})])
    second = plan_payload(
        [
            step(
                "s1",
                "document.create",
                {"workspace": "demo", "path": "docs/replan.md", "content": "r"},
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            )
        ],
        goal_summary="手动重新规划",
    )
    run, _ = runtime.create_run(user, goal="手动重规划", autonomy_mode="assist")
    planned = runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[first]))
    assert planned.plan_version == 1
    runtime.request_manual_replan(user, run.id)
    result = runtime.advance_run(run.id, llm_client=FakeLLMClient(responses=[second]))
    assert result.plan_version == 2
    assert AgentPlan.objects.filter(agent_run=run).count() == 2
    assert AgentPlan.objects.get(agent_run=run, version=1).is_active is False
    # Assist mode remains plan-only after manual replan.
    assert result.status == AgentRun.Status.READY
    assert not (workspace_root / "demo" / "docs" / "replan.md").exists()
