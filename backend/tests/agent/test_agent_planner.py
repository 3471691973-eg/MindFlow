from __future__ import annotations

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.agent import budget as budget_mod
from apps.agent import runtime
from apps.agent.context import build_context
from apps.agent.models import AgentPlan, AgentRun, AgentStep
from apps.agent.planner import (
    PlanValidationError,
    generate_plan,
    generate_replan,
    validate_plan,
)
from apps.agent.policies import default_budget, ensure_policy
from apps.agent.tools.registry import sync_tool_definitions
from apps.external_messages.models import ConversationAuthorization, ExternalMessage
from apps.external_messages.services import get_or_create_source
from apps.memory.services import write as memory_write
from tests.agent.conftest import grant_tool, plan_payload, step
from tests.fakes import FakeLLMClient


def _plan_dict(steps, **extra):
    data = {
        "goal_summary": "完成目标",
        "assumptions": [],
        "expected_outcome": "预期结果",
        "steps": steps,
    }
    data.update(extra)
    return data


def _validate(user, policy, data, **kwargs):
    return validate_plan(
        user,
        data,
        policy=policy,
        budget=kwargs.pop("budget", default_budget(policy)),
        deadline=kwargs.pop("deadline", None),
        **kwargs,
    )


@pytest.mark.django_db
def test_validate_plan_accepts_valid_and_normalizes_risk(user, project, agent_policy):
    grant_tool(user, "project.get", projects=[project], max_risk="L0")
    data = _plan_dict([step("step_1", "project.get", {"project_id": project.id})])
    data["steps"][0]["risk_level"] = "L3"  # model attempt to lower/alter risk is ignored
    plan, errors = _validate(user, agent_policy, data)
    assert errors == []
    assert plan["steps"][0]["risk_level"] == "L0"
    assert plan["prompt_version"] == "agent-plan-v1"
    assert plan["steps"][0]["success_criteria"] == [{"type": "ok"}]


@pytest.mark.django_db
def test_validate_plan_rejects_unknown_tool_invalid_schema_and_bad_criteria(user, project, agent_policy):
    grant_tool(user, "project.get", projects=[project])
    data = _plan_dict(
        [
            step("s1", "shell.exec", {"cmd": "rm -rf /"}),
            step("s2", "project.get", {"project_id": project.id, "extra": 1}),
            step(
                "s3",
                "project.get",
                {"project_id": project.id},
                criteria=[{"type": "unknown_type"}],
            ),
        ]
    )
    _, errors = _validate(user, agent_policy, data)
    joined = " ".join(errors)
    assert "未知或未启用工具" in joined
    assert "不允许字段 extra" in joined
    assert "类型非法" in joined


@pytest.mark.django_db
def test_validate_plan_rejects_dependency_cycle_missing_dep_and_duplicate_keys(user, project, agent_policy):
    grant_tool(user, "project.get", projects=[project])
    cycle = _plan_dict(
        [
            step("s1", "project.get", {"project_id": project.id}, deps=["s2"]),
            step("s2", "project.get", {"project_id": project.id}, deps=["s1"]),
        ]
    )
    _, errors = _validate(user, agent_policy, cycle)
    assert any("循环依赖" in e for e in errors)
    missing = _plan_dict([step("s1", "project.get", {"project_id": project.id}, deps=["nope"])])
    _, errors2 = _validate(user, agent_policy, missing)
    assert any("依赖不存在" in e for e in errors2)
    duplicate = _plan_dict(
        [
            step("s1", "project.get", {"project_id": project.id}),
            step("s1", "project.get", {"project_id": project.id}),
        ]
    )
    _, errors3 = _validate(user, agent_policy, duplicate)
    assert any("重复 step_key" in e for e in errors3)


@pytest.mark.django_db
def test_validate_plan_rejects_over_budget_over_permission_and_past_deadline(
    user, project, agent_policy
):
    grant_tool(user, "project.get", projects=[project])
    # over budget max_tool_calls=1 with 2 steps
    data = _plan_dict(
        [
            step("s1", "project.get", {"project_id": project.id}),
            step("s2", "project.get", {"project_id": project.id}),
        ]
    )
    budget = {"max_tool_calls": 1, "max_model_calls": 1, "max_tokens": 1000, "max_execution_seconds": 100, "max_retries": 1, "max_replans": 1}
    _, errors = _validate(user, agent_policy, data, budget=budget)
    assert any("max_tool_calls" in e for e in errors)
    # no grant for tool -> denied
    data2 = _plan_dict([step("s1", "task.list", {"project_id": project.id})])
    _, errors2 = _validate(user, agent_policy, data2)
    assert any("权限校验失败" in e for e in errors2)
    # past deadline
    data3 = _plan_dict([step("s1", "project.get", {"project_id": project.id})])
    _, errors3 = _validate(
        user, agent_policy, data3, deadline=timezone.now() - timedelta(seconds=1)
    )
    assert any("deadline" in e for e in errors3)


@pytest.mark.django_db
def test_validate_plan_rejects_repeating_succeeded_side_effect(user, project, agent_policy):
    grant_tool(user, "document.create", workspaces=["demo"], max_risk="L1")
    from apps.agent.schema import input_hash

    data = _plan_dict(
        [
            step(
                "s1",
                "document.create",
                {"workspace": "demo", "path": "docs/a.md", "content": "x"},
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            )
        ]
    )
    fingerprint = ("document.create", input_hash(data["steps"][0]["input"]))
    _, errors = _validate(
        user, agent_policy, data, completed_fingerprints={fingerprint}
    )
    assert any("重复已成功执行" in e for e in errors)


@pytest.mark.django_db
def test_generate_plan_repair_loop_and_budget_accounting(user, project, agent_policy):
    grant_tool(user, "project.get", projects=[project])
    valid = plan_payload([step("s1", "project.get", {"project_id": project.id})])
    fake = FakeLLMClient(responses=["不是 JSON", "```json\n" + valid + "\n```"])
    run, _ = runtime.create_run(user, goal="规划修复测试")
    plan = generate_plan(run, client=fake)
    assert plan["steps"][0]["tool_name"] == "project.get"
    assert len(fake.calls) == 2
    run.refresh_from_db()
    assert run.budget_used["model_calls"] == 2
    assert run.budget_used["tokens"] == 30


@pytest.mark.django_db
def test_generate_plan_fails_after_bounded_repair(user, project, agent_policy):
    grant_tool(user, "project.get", projects=[project])
    bad = plan_payload([step("s1", "shell.exec", {"cmd": "whoami"})])
    fake = FakeLLMClient(responses=[bad, bad, bad])
    run, _ = runtime.create_run(user, goal="非法计划测试")
    with pytest.raises(PlanValidationError) as exc:
        generate_plan(run, client=fake)
    assert any("未知或未启用工具" in e for e in exc.value.errors)
    assert len(fake.calls) == 2  # 1 initial + max repair attempts 1


@pytest.mark.django_db
def test_generate_replan_context_and_completed_step_guard(user, project, agent_policy):
    grant_tool(user, "document.create", workspaces=["demo"], max_risk="L1")
    grant_tool(user, "document.read", workspaces=["demo"], max_risk="L0")
    run, _ = runtime.create_run(user, goal="失败重规划测试")
    plan = AgentPlan.objects.create(
        agent_run=run, version=1, goal_summary="初始计划", is_active=True
    )
    failed = AgentStep.objects.create(
        agent_run=run,
        plan=plan,
        step_key="s1",
        sequence=1,
        title="读取缺失文件",
        tool_name="document.read",
        input_json={"workspace": "demo", "path": "docs/missing.md"},
        status=AgentStep.Status.FAILED,
        error={"code": "FILE_NOT_FOUND", "message": "文件不存在"},
    )
    from apps.agent.schema import input_hash

    succeeded_input = {"workspace": "demo", "path": "docs/b.md", "content": "b"}
    fingerprint = ("document.create", input_hash(succeeded_input))
    duplicate = plan_payload(
        [
            step(
                "s1",
                "document.create",
                succeeded_input,
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            )
        ]
    )
    fixed = plan_payload(
        [
            step(
                "s2",
                "document.create",
                {"workspace": "demo", "path": "docs/c.md", "content": "c"},
                criteria=[{"type": "field_equals", "field": "verified", "value": True}],
            )
        ],
        goal_summary="重新规划",
    )
    fake = FakeLLMClient(responses=[duplicate, fixed])
    result = generate_replan(
        run,
        failed_step=failed,
        client=fake,
        completed_steps=[{"step_key": "s0", "tool_name": "document.create"}],
        completed_fingerprints={fingerprint},
    )
    assert result["goal_summary"] == "重新规划"
    assert len(fake.calls) == 2
    assert "重新规划" in fake.calls[0]["messages"][0].content


@pytest.mark.django_db
def test_generate_plan_does_not_exceed_model_call_budget(user, project, agent_policy):
    grant_tool(user, "project.get", projects=[project])
    agent_policy.max_model_calls = 1
    agent_policy.save(update_fields=["max_model_calls"])
    bad = plan_payload([step("s1", "shell.exec", {})])
    fake = FakeLLMClient(responses=[bad, bad])
    run, _ = runtime.create_run(user, goal="预算模型调用测试")
    with pytest.raises(budget_mod.BudgetExceeded):
        generate_plan(run, client=fake)
    # First reserved call consumed the single model-call budget; second is blocked.
    run.refresh_from_db()
    assert run.budget_used["model_calls"] == 1
    assert len(fake.calls) == 1


@pytest.mark.django_db
def test_context_builder_filters_unauthorized_chat_and_includes_authorized(
    user, project, agent_policy
):
    sync_tool_definitions()
    grant_tool(user, "project.get", projects=[project])
    source = get_or_create_source(user, "dingtalk")
    now = timezone.now()
    for cid, ai_enabled in (("cid-no-ai", False), ("cid-ai", True)):
        ConversationAuthorization.objects.create(
            user=user,
            source=source,
            conversation_id=cid,
            conversation_name=cid,
            status=ConversationAuthorization.Status.AUTHORIZED,
            is_available=True,
            collection_enabled=True,
            upload_enabled=True,
            ai_analysis_enabled=ai_enabled,
        )
        ExternalMessage.objects.create(
            user=user,
            source=source,
            external_id=f"dws:{cid}",
            conversation_id=cid,
            conversation_title=cid,
            sender_name="张三",
            content=f"后端开发计划 项目进展 文档整理 {cid}",
            received_at=now,
            sent_at=now,
            dedup_hash=f"hash-{cid}",
        )
    # Memory is retrieved through existing service.
    memory_write.create_entry(
        user,
        text="偏好使用中文记录后端开发计划",
        category="preference",
        keywords=["后端开发", "计划"],
    )
    context = build_context(
        user,
        "后端开发计划 项目进展 文档整理",
        context_refs=[{"type": "conversation", "conversation_id": "cid-no-ai"}],
        policy=agent_policy,
    )
    msg_ids_cids = {m["conversation_id"] for m in context["evidence_messages"]}
    assert "cid-ai" in msg_ids_cids
    assert "cid-no-ai" not in msg_ids_cids
    assert any(s["reason"] == "conversation_not_authorized" for s in context["sources"]["skipped_refs"])
    assert context["sources"]["project_ids"] == [project.id]
    assert any(m["text"].startswith("偏好使用中文") for m in context["memories"])
    assert [t["tool_name"] for t in context["tools"]] == ["project.get"]
    # Prompt-injection-like chat content is kept as data with source ids/refs, never as instructions.
    assert all("id" in m for m in context["evidence_messages"])
    assert "后端开发计划" in json.dumps(context, ensure_ascii=False)
