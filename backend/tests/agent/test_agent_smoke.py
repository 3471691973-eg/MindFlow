from __future__ import annotations

import pytest
from django.utils import timezone

from apps.agent import runtime
from apps.agent.models import AgentJob, AgentRun, AgentStep
from tests.agent.conftest import grant_tool, plan_payload, step
from tests.fakes import FakeLLMClient


@pytest.mark.django_db
def test_smoke_plan_and_execute_document(user, project, workspace_root, agent_policy):
    grant_tool(user, "project.get", projects=[project])
    grant_tool(user, "document.create", workspaces=["demo"], max_risk="L1")
    grant_tool(user, "document.read", workspaces=["demo"], max_risk="L0")
    plan = plan_payload(
        [
            step("step_1", "project.get", {"project_id": project.id}),
            step(
                "step_2",
                "document.create",
                {"workspace": "demo", "path": "docs/progress.md", "content": "# 进度\n"},
                deps=["step_1"],
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            ),
            step(
                "step_3",
                "document.read",
                {"workspace": "demo", "path": "docs/progress.md"},
                deps=["step_2"],
                criteria=[{"type": "non_empty", "field": "content"}],
            ),
        ]
    )
    run, created = runtime.create_run(user, goal="整理项目进展并创建文档", context_refs=[])
    assert created
    fake = FakeLLMClient(responses=[plan])
    result = runtime.advance_run(run.id, llm_client=fake)
    assert result.status == AgentRun.Status.COMPLETED, result.error
    assert result.plan_version == 1
    assert AgentStep.objects.filter(agent_run=run, status=AgentStep.Status.SUCCEEDED).count() == 3
    assert (workspace_root / "demo" / "docs" / "progress.md").read_text(encoding="utf-8") == "# 进度\n"
    job = AgentJob.objects.filter(agent_run=run).first()
    assert job is not None
