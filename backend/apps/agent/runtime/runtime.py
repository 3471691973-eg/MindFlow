"""Autonomous Agent runtime: planning, policy, execution, observation, retries, replanning."""

from __future__ import annotations

import logging
import time
from datetime import datetime

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common import error_codes
from apps.common.exceptions import AppError

from .. import budget as budget_mod
from ..approvals import approval_is_valid, request_approval
from ..events import record_event
from ..models import (
    AgentJob,
    AgentPlan,
    AgentPolicy,
    AgentRun,
    AgentStep,
    ApprovalRequest,
    ToolDefinition,
    ToolExecution,
    ToolGrant,
)
from ..planner import (
    PLANNER_PROMPT_VERSION,
    PlanValidationError,
    generate_plan,
    generate_replan,
)
from ..policies import (
    build_idempotency_key,
    can_execute,
    ensure_policy,
    ensure_profile,
    merge_budget,
    policy_snapshot,
)
from ..redaction import redact
from ..schema import input_hash, validate_schema
from ..tools.errors import ToolError
from ..tools.executor import (
    failure_output,
    redacted_for_storage,
    run_tool_handler,
)
from . import jobs as jobs_mod
from .observation import evaluate_step
from .state_machine import transition_run, transition_step

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = {
    AgentRun.Status.COMPLETED,
    AgentRun.Status.FAILED,
    AgentRun.Status.CANCELLED,
    AgentRun.Status.EXPIRED,
}
ACTIVE_STATUSES = {
    AgentRun.Status.QUEUED,
    AgentRun.Status.PLANNING,
    AgentRun.Status.READY,
    AgentRun.Status.RUNNING,
    AgentRun.Status.PAUSED,
    AgentRun.Status.WAITING_APPROVAL,
    AgentRun.Status.RETRYING,
}


def create_run(
    user,
    *,
    goal: str,
    context_refs=None,
    autonomy_mode: str | None = None,
    deadline: datetime | None = None,
    budget: dict | None = None,
    idempotency_key: str | None = None,
    trigger: str = "manual",
    profile=None,
) -> tuple[AgentRun, bool]:
    if not getattr(settings, "AGENT_ENABLED", True):
        raise AppError(code=error_codes.AGENT_DISABLED, message="Agent 功能未启用", status=503)
    goal = (goal or "").strip()
    if not goal:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="goal 不能为空", status=400)
    if len(goal) > 4000:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="goal 过长", status=400)
    policy = ensure_policy(user)
    profile = profile or ensure_profile(user)
    if not profile.enabled or not policy.enabled:
        raise AppError(code=error_codes.AGENT_DISABLED, message="Agent 已停用", status=409)
    if policy.kill_switch:
        raise AppError(code=error_codes.AGENT_KILL_SWITCH, message="Kill Switch 已开启", status=409)
    mode = autonomy_mode or policy.autonomy_mode or profile.autonomy_mode
    if mode not in AgentRun.AutonomyMode.values:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="autonomy_mode 非法", status=400)
    if deadline is not None and timezone.is_naive(deadline):
        deadline = timezone.make_aware(deadline, timezone.utc)
    if deadline is not None and deadline <= timezone.now():
        raise AppError(code=error_codes.VALIDATION_ERROR, message="deadline 必须晚于当前时间", status=400)
    if context_refs is None:
        context_refs = []
    if not isinstance(context_refs, list) or len(context_refs) > 30:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="context_refs 非法", status=400)
    merged_budget, budget_errors = merge_budget(policy, budget)
    if budget_errors:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="执行预算不合法",
            status=400,
            details={"errors": budget_errors},
        )
    key = (idempotency_key or "").strip()[:80] or None
    if key:
        existing = AgentRun.objects.filter(owner=user, idempotency_key=key).first()
        if existing is not None:
            return existing, False
    with transaction.atomic():
        active_count = AgentRun.objects.filter(owner=user, status__in=ACTIVE_STATUSES).count()
        if active_count >= profile.max_concurrent_runs:
            raise AppError(
                code=error_codes.CONFLICT,
                message="并发 Agent 运行数已达上限",
                status=409,
            )
        run = AgentRun.objects.create(
            owner=user,
            profile=profile,
            goal=goal,
            status=AgentRun.Status.QUEUED,
            autonomy_mode=mode,
            trigger=trigger,
            context_refs=context_refs,
            policy_snapshot=policy_snapshot(policy),
            idempotency_key=key,
            execution_budget=merged_budget,
            budget_used={},
            deadline=deadline,
        )
        record_event(run, "run_created", payload={"autonomy_mode": mode, "trigger": trigger})
    jobs_mod.enqueue_run_job(run, job_type="advance")
    return run, True


def get_run(user, run_id: int) -> AgentRun:
    run = AgentRun.objects.filter(owner=user, id=run_id).first()
    if run is None:
        raise AppError(code=error_codes.AGENT_RUN_NOT_FOUND, message="Agent 运行不存在", status=404)
    return run


def _get_locked_run(run_id: int) -> AgentRun:
    return AgentRun.objects.select_for_update().select_related("owner").get(pk=run_id)


def _worker_lease_owned(run_id: int, worker_id: str) -> bool:
    """Fencing check: only the current lease owner may mutate a run."""
    if not worker_id:
        return True
    return AgentJob.objects.filter(
        agent_run_id=run_id,
        status=AgentJob.Status.RUNNING,
        lease_owner=worker_id,
        lease_expires_at__gt=timezone.now(),
    ).exists()


def _fail_run(run_id: int, code: str, message: str, *, status: str = AgentRun.Status.FAILED) -> AgentRun:
    now = timezone.now()
    with transaction.atomic():
        run = _get_locked_run(run_id)
        if run.status in {AgentRun.Status.CANCELLED, AgentRun.Status.COMPLETED}:
            return run
        if run.status in {AgentRun.Status.FAILED, AgentRun.Status.EXPIRED}:
            return run
        transition_run(run, status)
        run.error = {"code": code, "message": message[:500]}
        run.completed_at = now
        run.version += 1
        run.save(update_fields=["status", "error", "completed_at", "version", "updated_at"])
        AgentStep.objects.filter(
            agent_run=run,
            status__in=[
                AgentStep.Status.PENDING,
                AgentStep.Status.RUNNING,
                AgentStep.Status.WAITING_APPROVAL,
            ],
        ).update(status=AgentStep.Status.CANCELLED, updated_at=now)
        ApprovalRequest.objects.filter(
            owner=run.owner, agent_run=run, status=ApprovalRequest.Status.PENDING
        ).update(status=ApprovalRequest.Status.CANCELLED, updated_at=now)
        record_event(
            run,
            "run_failed" if status == AgentRun.Status.FAILED else "run_expired",
            payload={"code": code, "message": message[:300]},
        )
    jobs_mod.cancel_run_jobs(run)
    return run


def active_goal_summary(run: AgentRun) -> str:
    plan = AgentPlan.objects.filter(agent_run=run, is_active=True).first()
    return plan.goal_summary if plan else run.goal[:200]


def _write_experience_memory(run: AgentRun) -> None:
    """Submit one concise long-term experience to the existing memory service."""
    try:
        from apps.memory.services import write as memory_write

        summary = active_goal_summary(run)
        text = f"Agent 已完成目标：{summary[:80]}（{run.plan_version} 版计划）"
        memory_write.create_entry(
            run.owner,
            text=text,
            category="project",
            keywords=["agent", "完成目标"],
            importance=4,
            confidence=0.8,
            source_type="system_record",
            evidence=f"agent_run:{run.id}",
            metadata={"agent_run_id": run.id, "agent_experience": True},
        )
    except Exception as exc:  # noqa: BLE001 - memory is optional, never fail run completion
        logger.info("agent_experience_memory_skipped run_id=%s reason=%s", run.id, exc.__class__.__name__)


def _complete_run(run_id: int) -> AgentRun:
    now = timezone.now()
    with transaction.atomic():
        run = _get_locked_run(run_id)
        if run.status in TERMINAL_STATUSES:
            return run
        active_plan = AgentPlan.objects.filter(agent_run=run, is_active=True).first()
        active_steps = list(
            AgentStep.objects.filter(agent_run=run, plan=active_plan).order_by("sequence")
        ) if active_plan else []
        if not active_steps or not all(s.status == AgentStep.Status.SUCCEEDED for s in active_steps):
            return run
        all_steps = list(AgentStep.objects.filter(agent_run=run))
        transition_run(run, AgentRun.Status.COMPLETED)
        run.status = AgentRun.Status.COMPLETED
        run.error = {}
        run.completed_at = now
        run.result = {
            "goal_summary": active_plan.goal_summary,
            "steps_total": len(all_steps),
            "steps_succeeded": sum(
                1 for s in all_steps if s.status == AgentStep.Status.SUCCEEDED
            ),
            "plan_version": run.plan_version,
            "budget_used": budget_mod.used_dict(run),
        }
        run.version += 1
        run.save(
            update_fields=["status", "error", "result", "completed_at", "version", "updated_at"]
        )
        record_event(run, "run_completed", payload={"budget_used": run.result["budget_used"]})
    _write_experience_memory(run)
    return run


def cancel_run(user, run_id: int, *, reason: str = "") -> AgentRun:
    run = get_run(user, run_id)
    now = timezone.now()
    with transaction.atomic():
        locked = _get_locked_run(run.pk)
        if locked.status == AgentRun.Status.CANCELLED:
            return locked
        if locked.status in TERMINAL_STATUSES:
            raise AppError(
                code=error_codes.AGENT_RUN_STATE_INVALID,
                message="运行已结束，无法取消",
                status=409,
            )
        transition_run(locked, AgentRun.Status.CANCELLED)
        locked.cancelled_at = now
        locked.completed_at = now
        locked.error = {"code": "CANCELLED_BY_USER", "message": (reason or "用户取消")[:500]}
        locked.version += 1
        locked.save(
            update_fields=[
                "status",
                "cancelled_at",
                "completed_at",
                "error",
                "version",
                "updated_at",
            ]
        )
        AgentStep.objects.filter(agent_run=locked).exclude(
            status=AgentStep.Status.SUCCEEDED
        ).update(status=AgentStep.Status.CANCELLED, updated_at=now)
        ToolExecution.objects.filter(
            agent_run=locked,
            status__in=[
                ToolExecution.Status.PENDING,
                ToolExecution.Status.WAITING_APPROVAL,
                ToolExecution.Status.RUNNING,
            ],
        ).update(
            status=ToolExecution.Status.CANCELLED,
            error_code="RUN_CANCELLED",
            completed_at=now,
            updated_at=now,
        )
        ApprovalRequest.objects.filter(
            owner=user, agent_run=locked, status=ApprovalRequest.Status.PENDING
        ).update(
            status=ApprovalRequest.Status.CANCELLED,
            rejection_reason="运行已取消",
            updated_at=now,
        )
        record_event(locked, "run_cancelled", payload={"reason": (reason or "")[:200]})
    jobs_mod.cancel_run_jobs(locked)
    return locked


def pause_run(user, run_id: int) -> AgentRun:
    run = get_run(user, run_id)
    with transaction.atomic():
        locked = _get_locked_run(run.pk)
        if locked.status == AgentRun.Status.PAUSED:
            return locked
        if locked.status not in {
            AgentRun.Status.QUEUED,
            AgentRun.Status.PLANNING,
            AgentRun.Status.READY,
            AgentRun.Status.RUNNING,
            AgentRun.Status.RETRYING,
        }:
            raise AppError(
                code=error_codes.AGENT_RUN_STATE_INVALID,
                message="当前状态不能暂停",
                status=409,
            )
        transition_run(locked, AgentRun.Status.PAUSED)
        locked.version += 1
        locked.save(update_fields=["status", "version", "updated_at"])
        record_event(locked, "run_paused", payload={})
    jobs_mod.cancel_run_jobs(locked)
    return locked


def resume_run(user, run_id: int) -> AgentRun:
    run = get_run(user, run_id)
    with transaction.atomic():
        locked = _get_locked_run(run.pk)
        if locked.status != AgentRun.Status.PAUSED:
            raise AppError(
                code=error_codes.AGENT_RUN_STATE_INVALID,
                message="只有已暂停的运行可以恢复",
                status=409,
            )
        policy = ensure_policy(user)
        if policy.kill_switch or not policy.enabled:
            raise AppError(
                code=error_codes.AGENT_KILL_SWITCH, message="Kill Switch 已开启", status=409
            )
        for step in AgentStep.objects.select_for_update().filter(
            agent_run=locked, status=AgentStep.Status.RUNNING
        ):
            step.status = AgentStep.Status.PENDING
            step.started_at = None
            step.save(update_fields=["status", "started_at", "updated_at"])
        if locked.plan_version == 0:
            locked.status = AgentRun.Status.QUEUED
        elif locked.current_step_id and AgentStep.objects.filter(
            pk=locked.current_step_id, status=AgentStep.Status.WAITING_APPROVAL
        ).exists():
            locked.status = AgentRun.Status.WAITING_APPROVAL
        else:
            locked.status = AgentRun.Status.RUNNING
        locked.version += 1
        locked.save(update_fields=["status", "version", "updated_at"])
        record_event(locked, "run_resumed", payload={})
    if locked.status != AgentRun.Status.WAITING_APPROVAL:
        jobs_mod.enqueue_run_job(locked, job_type="advance")
    return locked


def request_manual_replan(user, run_id: int) -> AgentRun:
    run = get_run(user, run_id)
    with transaction.atomic():
        locked = _get_locked_run(run.pk)
        if locked.status in TERMINAL_STATUSES or locked.status == AgentRun.Status.PAUSED:
            raise AppError(
                code=error_codes.AGENT_RUN_STATE_INVALID,
                message="当前状态不能重新规划",
                status=409,
            )
        if locked.status not in {
            AgentRun.Status.READY,
            AgentRun.Status.RUNNING,
            AgentRun.Status.RETRYING,
            AgentRun.Status.PLANNING,
        }:
            raise AppError(
                code=error_codes.AGENT_RUN_STATE_INVALID,
                message="当前状态不能重新规划",
                status=409,
            )
        locked.status = AgentRun.Status.PLANNING
        locked.version += 1
        locked.save(update_fields=["status", "version", "updated_at"])
        record_event(locked, "replan_requested", payload={"manual": True})
    job = jobs_mod.enqueue_run_job(locked, job_type="advance")
    type(job).objects.filter(pk=job.pk).update(payload={"run_id": locked.id, "mode": "replan"})
    return locked


def kill_switch(user, *, enabled: bool, reason: str = "") -> AgentPolicy:
    policy = ensure_policy(user)
    now = timezone.now()
    with transaction.atomic():
        policy = AgentPolicy.objects.select_for_update().get(pk=policy.pk)
        policy.kill_switch = bool(enabled)
        policy.version += 1
        policy.save(update_fields=["kill_switch", "version", "updated_at"])
    if enabled:
        active_runs = list(AgentRun.objects.filter(owner=user, status__in=ACTIVE_STATUSES))
        for run in active_runs:
            with transaction.atomic():
                locked = _get_locked_run(run.pk)
                if locked.status in TERMINAL_STATUSES:
                    continue
                locked.status = AgentRun.Status.CANCELLED
                locked.cancelled_at = now
                locked.completed_at = now
                locked.error = {
                    "code": "KILL_SWITCH",
                    "message": (reason or "用户开启 Kill Switch")[:500],
                }
                locked.version += 1
                locked.save(
                    update_fields=[
                        "status",
                        "cancelled_at",
                        "completed_at",
                        "error",
                        "version",
                        "updated_at",
                    ]
                )
                AgentStep.objects.filter(agent_run=locked).exclude(
                    status=AgentStep.Status.SUCCEEDED
                ).update(status=AgentStep.Status.CANCELLED, updated_at=now)
                ToolExecution.objects.filter(
                    agent_run=locked,
                    status__in=[
                        ToolExecution.Status.PENDING,
                        ToolExecution.Status.WAITING_APPROVAL,
                        ToolExecution.Status.RUNNING,
                    ],
                ).update(
                    status=ToolExecution.Status.CANCELLED,
                    error_code="KILL_SWITCH",
                    completed_at=now,
                    updated_at=now,
                )
                ApprovalRequest.objects.filter(
                    agent_run=locked, status=ApprovalRequest.Status.PENDING
                ).update(status=ApprovalRequest.Status.CANCELLED, updated_at=now)
                record_event(
                    locked,
                    "kill_switch_cancelled",
                    payload={"reason": (reason or "")[:200]},
                )
            jobs_mod.cancel_run_jobs(locked)
    return policy


def _persist_plan(
    run_id: int,
    plan_data: dict,
    *,
    created_by: str,
    replan: bool,
) -> AgentRun:
    now = timezone.now()
    with transaction.atomic():
        run = _get_locked_run(run_id)
        if run.status in TERMINAL_STATUSES or run.status == AgentRun.Status.PAUSED:
            return run
        old_active = AgentPlan.objects.filter(agent_run=run, is_active=True)
        if replan:
            AgentStep.objects.filter(
                agent_run=run,
                plan__in=old_active,
                status__in=[
                    AgentStep.Status.PENDING,
                    AgentStep.Status.RUNNING,
                    AgentStep.Status.WAITING_APPROVAL,
                ],
            ).update(status=AgentStep.Status.CANCELLED, updated_at=now)
        max_version = max(
            run.plan_version,
            AgentPlan.objects.filter(agent_run=run)
            .order_by("-version")
            .values_list("version", flat=True)
            .first()
            or 0,
        )
        version = max_version + 1
        old_active.update(is_active=False)
        risks = [s["risk_level"] for s in plan_data["steps"]]
        max_risk = max(risks, key=lambda r: "L0L1L2L3".find(r)) if risks else "L0"
        plan = AgentPlan.objects.create(
            agent_run=run,
            version=version,
            goal_summary=plan_data["goal_summary"],
            plan_json=plan_data,
            assumptions=plan_data.get("assumptions", []),
            expected_outcome=plan_data.get("expected_outcome", ""),
            risk_assessment={"max_risk_level": max_risk},
            created_by=created_by,
            is_active=True,
        )
        max_retries = max(0, min(int(budget_mod.budget_dict(run).get("max_retries", 2)), 2))
        for seq, item in enumerate(plan_data["steps"], start=1):
            AgentStep.objects.create(
                agent_run=run,
                plan=plan,
                step_key=item["step_key"],
                sequence=seq,
                title=item["title"],
                description=item.get("description", ""),
                step_type="tool",
                status=AgentStep.Status.PENDING,
                dependencies=item.get("dependencies", []),
                tool_name=item["tool_name"],
                input_json=item["input"],
                success_criteria=item.get("success_criteria", [{"type": "ok"}]),
                risk_level=item["risk_level"],
                max_retries=max_retries,
                timeout_seconds=item.get("timeout_seconds", 30),
            )
        run.plan_version = version
        run.risk_level = max_risk
        run.current_step = None
        if run.started_at is None:
            run.started_at = now
        if run.autonomy_mode == AgentRun.AutonomyMode.ASSIST:
            run.status = AgentRun.Status.READY
        else:
            run.status = AgentRun.Status.RUNNING
        run.version += 1
        run.save(
            update_fields=[
                "plan_version",
                "risk_level",
                "current_step",
                "started_at",
                "status",
                "version",
                "updated_at",
            ]
        )
        record_event(
            run,
            "plan_created" if not replan else "plan_replanned",
            payload={
                "plan_id": plan.id,
                "version": version,
                "steps": len(plan_data["steps"]),
                "max_risk_level": max_risk,
                "created_by": created_by,
                "prompt_version": PLANNER_PROMPT_VERSION,
            },
        )
        if run.autonomy_mode == AgentRun.AutonomyMode.ASSIST:
            record_event(run, "run_ready_plan_only", payload={"plan_version": version})
        return run


def _plan_phase(
    run_id: int,
    *,
    llm_client=None,
    force_replan: bool = False,
) -> AgentRun:
    run = AgentRun.objects.select_related("owner").get(pk=run_id)
    if run.status in TERMINAL_STATUSES or run.status in {
        AgentRun.Status.PAUSED,
        AgentRun.Status.WAITING_APPROVAL,
    }:
        return run
    policy = ensure_policy(run.owner)
    replan = force_replan or run.plan_version > 0
    completed_steps = []
    failed_step = None
    fingerprints = set()
    if replan:
        last_plan = AgentPlan.objects.filter(agent_run=run).order_by("-version").first()
        if last_plan:
            for step in AgentStep.objects.filter(agent_run=run, plan=last_plan).order_by("sequence"):
                if step.status == AgentStep.Status.SUCCEEDED:
                    completed_steps.append(
                        {
                            "step_key": step.step_key,
                            "title": step.title,
                            "tool_name": step.tool_name,
                            "status": "succeeded",
                        }
                    )
                    if step.risk_level != "L0":
                        fingerprints.add((step.tool_name, input_hash(step.input_json)))
                elif step.status == AgentStep.Status.FAILED:
                    failed_step = {
                        "step_key": step.step_key,
                        "title": step.title,
                        "tool_name": step.tool_name,
                        "input": step.input_json,
                        "error": step.error,
                    }
        if failed_step is None:
            failed_step = {
                "step_key": "manual_replan",
                "title": "用户请求重新规划",
                "tool_name": "",
                "input": {},
                "error": {"code": "MANUAL_REPLAN", "message": "用户手动要求重新规划"},
            }
        if not budget_mod.consume_replan(run_id):
            return _fail_run(run_id, "AGENT_BUDGET_EXCEEDED", "重新规划次数超过预算")
        with transaction.atomic():
            run = _get_locked_run(run_id)
            if run.status in TERMINAL_STATUSES or run.status == AgentRun.Status.PAUSED:
                return run
            run.status = AgentRun.Status.PLANNING
            run.version += 1
            run.save(update_fields=["status", "version", "updated_at"])
    else:
        with transaction.atomic():
            run = _get_locked_run(run_id)
            if run.status in TERMINAL_STATUSES or run.status == AgentRun.Status.PAUSED:
                return run
            run.status = AgentRun.Status.PLANNING
            run.started_at = run.started_at or timezone.now()
            run.version += 1
            run.save(update_fields=["status", "started_at", "version", "updated_at"])

    run = AgentRun.objects.select_related("owner").get(pk=run_id)
    try:
        if replan:
            plan_data = generate_replan(
                run,
                failed_step=failed_step,
                client=llm_client,
                policy=policy,
                completed_steps=completed_steps,
                completed_fingerprints=fingerprints,
            )
        else:
            plan_data = generate_plan(run, client=llm_client, policy=policy)
    except budget_mod.BudgetExceeded as exc:
        return _fail_run(run_id, "AGENT_BUDGET_EXCEEDED", exc.message)
    except budget_mod.DeadlineExceeded as exc:
        return _fail_run(
            run_id,
            "AGENT_DEADLINE_EXCEEDED",
            exc.message,
            status=AgentRun.Status.EXPIRED,
        )
    except budget_mod.RunStopped:
        return AgentRun.objects.get(pk=run_id)
    except PlanValidationError as exc:
        return _fail_run(
            run_id,
            "AGENT_PLAN_INVALID",
            "; ".join(exc.errors[:5]) if exc.errors else exc.message,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("agent_plan_failed run_id=%s error=%s", run_id, exc.__class__.__name__)
        return _fail_run(run_id, "AGENT_PLAN_FAILED", "规划失败，请稍后重试")
    return _persist_plan(
        run_id,
        plan_data,
        created_by="replanner" if replan else "planner",
        replan=replan,
    )


def _make_cancel_check(run_id: int):
    state = {"checked": 0.0, "cancel": False}

    def check() -> bool:
        now = time.monotonic()
        if now - state["checked"] >= 0.2:
            state["checked"] = now
            status = (
                AgentRun.objects.filter(pk=run_id).values_list("status", flat=True).first()
            )
            state["cancel"] = status in {AgentRun.Status.CANCELLED, AgentRun.Status.PAUSED}
        return state["cancel"]

    return check


def _next_action(run_id: int) -> dict:
    now = timezone.now()
    with transaction.atomic():
        run = _get_locked_run(run_id)
        if run.status in TERMINAL_STATUSES or run.status in {
            AgentRun.Status.PAUSED,
            AgentRun.Status.WAITING_APPROVAL,
            AgentRun.Status.READY,
            AgentRun.Status.PLANNING,
            AgentRun.Status.QUEUED,
        }:
            return {"action": "stop", "run": run}
        try:
            budget_mod.check_run_active(run, now=now)
            budget_mod.check_deadline_and_limits(run, now=now)
            budget_mod.check_tool_budget(run, now=now)
        except budget_mod.DeadlineExceeded as exc:
            return {
                "action": "fail",
                "code": "AGENT_DEADLINE_EXCEEDED",
                "message": exc.message,
                "status": AgentRun.Status.EXPIRED,
            }
        except budget_mod.BudgetExceeded as exc:
            return {"action": "fail", "code": "AGENT_BUDGET_EXCEEDED", "message": exc.message}
        except budget_mod.RunStopped:
            return {"action": "stop", "run": run}
        plan = AgentPlan.objects.filter(agent_run=run, is_active=True).first()
        if plan is None:
            return {"action": "fail", "code": "AGENT_PLAN_NOT_FOUND", "message": "缺少执行计划"}
        steps = list(AgentStep.objects.filter(agent_run=run, plan=plan).order_by("sequence"))
        for step in steps:
            if step.status == AgentStep.Status.RUNNING:
                step.status = AgentStep.Status.PENDING
                step.save(update_fields=["status", "updated_at"])
                ToolExecution.objects.filter(
                    agent_step=step, status=ToolExecution.Status.RUNNING
                ).update(
                    status=ToolExecution.Status.FAILED,
                    error_code="WORKER_LOST",
                    error_message="Worker 中断，等待重试",
                    updated_at=now,
                )
        waiting = [s for s in steps if s.status == AgentStep.Status.WAITING_APPROVAL]
        if waiting:
            if run.status != AgentRun.Status.WAITING_APPROVAL:
                transition_run(run, AgentRun.Status.WAITING_APPROVAL)
                run.status = AgentRun.Status.WAITING_APPROVAL
                run.current_step = waiting[0]
                run.version += 1
                run.save(update_fields=["status", "current_step", "version", "updated_at"])
            return {"action": "waiting", "run": run}
        failed = [s for s in steps if s.status == AgentStep.Status.FAILED]
        if failed:
            return {"action": "failed_step", "step_id": failed[0].id}
        if all(s.status == AgentStep.Status.SUCCEEDED for s in steps):
            return {"action": "complete"}
        by_key = {s.step_key: s for s in steps}
        pending = [s for s in steps if s.status == AgentStep.Status.PENDING]
        runnable = []
        for step in pending:
            deps_ok = True
            for dep in step.dependencies or []:
                dep_step = by_key.get(dep)
                if dep_step is None or dep_step.status != AgentStep.Status.SUCCEEDED:
                    deps_ok = False
                    break
            if deps_ok:
                runnable.append(step)
        if not runnable:
            return {
                "action": "fail",
                "code": "AGENT_STEP_BLOCKED",
                "message": "存在无法继续执行的依赖步骤",
            }
        step = runnable[0]
        if run.status == AgentRun.Status.RETRYING:
            transition_run(run, AgentRun.Status.RUNNING)
            run.status = AgentRun.Status.RUNNING
            run.save(update_fields=["status", "updated_at"])
        return {"action": "execute", "step_id": step.id}


def _find_valid_approval(
    run: AgentRun,
    step: AgentStep,
    tool,
    input_data: dict,
    policy: AgentPolicy,
    *,
    grant: ToolGrant | None = None,
    plan_version: int | None = None,
):
    approvals = ApprovalRequest.objects.filter(
        owner=run.owner,
        agent_run=run,
        agent_step=step,
        status__in=[ApprovalRequest.Status.APPROVED, ApprovalRequest.Status.PENDING],
    ).order_by("-id")
    for approval in approvals:
        if approval_is_valid(
            approval,
            user=run.owner,
            run_id=run.id,
            step_id=step.id,
            tool_name=tool.tool_name,
            input_data=input_data,
            policy_version=policy.version,
            plan_version=plan_version,
            grant=grant,
        ):
            return approval
    return None


def _prepare_step(run_id: int, step_id: int, *, worker_id: str) -> dict:
    now = timezone.now()
    with transaction.atomic():
        run = _get_locked_run(run_id)
        if run.status in TERMINAL_STATUSES or run.status == AgentRun.Status.PAUSED:
            return {"action": "stop", "run": run}
        step = AgentStep.objects.select_for_update().get(pk=step_id, agent_run=run)
        if step.status == AgentStep.Status.SUCCEEDED:
            return {"action": "stop", "run": run}
        if step.status == AgentStep.Status.WAITING_APPROVAL:
            run.status = AgentRun.Status.WAITING_APPROVAL
            run.save(update_fields=["status", "updated_at"])
            return {"action": "stop", "run": run}
        try:
            budget_mod.check_tool_budget(run, now=now)
        except budget_mod.DeadlineExceeded as exc:
            return {
                "action": "fail",
                "code": "AGENT_DEADLINE_EXCEEDED",
                "message": exc.message,
                "status": AgentRun.Status.EXPIRED,
            }
        except budget_mod.BudgetExceeded as exc:
            return {"action": "fail", "code": "AGENT_BUDGET_EXCEEDED", "message": exc.message}
        tool = ToolDefinition.objects.filter(tool_name=step.tool_name).first()
        if tool is None or not tool.enabled:
            return {"action": "fail", "code": "AGENT_TOOL_DENIED", "message": "工具不存在或未启用"}
        schema_errors = validate_schema(tool.input_schema, step.input_json or {}, "$")
        if schema_errors:
            return {
                "action": "step_invalid",
                "code": "INPUT_VALIDATION_FAILED",
                "message": "; ".join(schema_errors[:5]),
            }
        policy = ensure_policy(run.owner)
        current_grant = ToolGrant.objects.filter(
            owner=run.owner, tool_definition=tool
        ).first()
        plan_version = (
            AgentPlan.objects.filter(pk=step.plan_id)
            .values_list("version", flat=True)
            .first()
            or run.plan_version
        )
        valid_approval = _find_valid_approval(
            run,
            step,
            tool,
            step.input_json or {},
            policy,
            grant=current_grant,
            plan_version=plan_version,
        )
        decision = can_execute(
            run.owner,
            tool,
            step.input_json or {},
            policy=policy,
            grant=current_grant,
            approval=valid_approval,
            execution=True,
        )
        if decision["denied"]:
            return {
                "action": "step_failed",
                "code": "AGENT_TOOL_DENIED",
                "message": decision["reason"],
                "risk_level": decision["risk_level"],
                "tool_id": tool.id,
                "policy_version": policy.version,
                "grant_id": decision.get("grant_id"),
            }
        if decision["requires_approval"]:
            approval = request_approval(
                run,
                step,
                tool,
                step.input_json or {},
                policy=policy,
                reason=decision["reason"],
            )
            idem = build_idempotency_key(
                owner_id=run.owner_id,
                tool=tool.tool_name,
                run_id=run.id,
                step_key=f"{step.plan_id}:{step.step_key}",
                input_data=step.input_json or {},
            )
            execution, _ = ToolExecution.objects.get_or_create(
                idempotency_key=idem,
                defaults={
                    "owner": run.owner,
                    "agent_run": run,
                    "agent_step": step,
                    "tool_definition": tool,
                    "status": ToolExecution.Status.WAITING_APPROVAL,
                    "input_redacted": redact(step.input_json or {}),
                    "risk_level": decision["risk_level"],
                    "approval_request": approval,
                },
            )
            if execution.approval_request_id != approval.id:
                execution.approval_request = approval
                execution.status = ToolExecution.Status.WAITING_APPROVAL
                execution.save(update_fields=["approval_request", "status", "updated_at"])
            ApprovalRequest.objects.filter(pk=approval.pk).update(tool_execution=execution)
            run.status = AgentRun.Status.WAITING_APPROVAL
            run.current_step = step
            run.risk_level = decision["risk_level"]
            run.version += 1
            run.save(
                update_fields=["status", "current_step", "risk_level", "version", "updated_at"]
            )
            return {"action": "waiting", "run": run, "approval_id": approval.id}

        idem = build_idempotency_key(
            owner_id=run.owner_id,
            tool=tool.tool_name,
            run_id=run.id,
            step_key=f"{step.plan_id}:{step.step_key}",
            input_data=step.input_json or {},
        )
        execution = ToolExecution.objects.select_for_update().filter(idempotency_key=idem).first()
        if execution is not None and execution.status == ToolExecution.Status.SUCCEEDED:
            step.status = AgentStep.Status.SUCCEEDED
            step.output_json = execution.output_redacted
            step.error = {}
            step.completed_at = now
            step.save(update_fields=["status", "output_json", "error", "completed_at", "updated_at"])
            run.current_step = None
            run.status = AgentRun.Status.RUNNING
            run.save(update_fields=["current_step", "status", "updated_at"])
            record_event(
                run,
                "tool_idempotent_replay",
                step_id=step.id,
                payload={"execution_id": execution.id, "tool_name": tool.tool_name},
            )
            return {"action": "stop", "run": run}
        try:
            budget_mod.consume_tool_call(run_id)
        except budget_mod.BudgetExceeded as exc:
            return {"action": "fail", "code": "AGENT_BUDGET_EXCEEDED", "message": exc.message}
        except budget_mod.DeadlineExceeded as exc:
            return {
                "action": "fail",
                "code": "AGENT_DEADLINE_EXCEEDED",
                "message": exc.message,
                "status": AgentRun.Status.EXPIRED,
            }
        if execution is None:
            execution = ToolExecution.objects.create(
                owner=run.owner,
                agent_run=run,
                agent_step=step,
                tool_definition=tool,
                idempotency_key=idem,
                status=ToolExecution.Status.RUNNING,
                attempts=1,
                input_redacted=redact(step.input_json or {}),
                risk_level=decision["risk_level"],
                approval_request=valid_approval,
                started_at=now,
                worker_id=worker_id,
            )
        else:
            execution.status = ToolExecution.Status.RUNNING
            execution.attempts += 1
            execution.error_code = ""
            execution.error_message = ""
            execution.approval_request = valid_approval
            execution.started_at = now
            execution.completed_at = None
            execution.worker_id = worker_id
            execution.save()
        step.status = AgentStep.Status.RUNNING
        step.started_at = step.started_at or now
        step.error = {}
        step.save(update_fields=["status", "started_at", "error", "updated_at"])
        run.current_step = step
        run.risk_level = decision["risk_level"]
        run.status = AgentRun.Status.RUNNING
        run.save(update_fields=["current_step", "risk_level", "status", "updated_at"])
        record_event(
            run,
            "tool_started",
            step_id=step.id,
            payload={
                "execution_id": execution.id,
                "tool_name": tool.tool_name,
                "risk_level": decision["risk_level"],
                "approved": bool(valid_approval),
            },
        )
        grant_id = decision.get("grant_id")
        grant_obj = ToolGrant.objects.filter(pk=grant_id).first() if grant_id else None
        return {
            "action": "execute",
            "execution_id": execution.id,
            "step_id": step.id,
            "run_id": run.id,
            "user_id": run.owner_id,
            "tool_name": tool.tool_name,
            "input": step.input_json or {},
            "allowed_projects": list(grant_obj.allowed_projects or []) if grant_obj else [],
            "allowed_workspaces": list(grant_obj.allowed_workspaces or []) if grant_obj else [],
            "idempotency_key": idem,
            "timeout_seconds": min(step.timeout_seconds, tool.timeout_seconds or step.timeout_seconds),
            "max_output_bytes": tool.max_output_bytes,
            "worker_id": worker_id,
        }


def _execute_handler(prep: dict) -> tuple[dict, str, str, bool]:
    run = AgentRun.objects.select_related("owner").get(pk=prep["run_id"])
    step = AgentStep.objects.get(pk=prep["step_id"])
    tool = ToolDefinition.objects.filter(tool_name=prep["tool_name"]).first()
    execution = ToolExecution.objects.get(pk=prep["execution_id"])
    ctx = {
        "user": run.owner,
        "run": run,
        "step": step,
        "execution": execution,
        "allowed_projects": prep["allowed_projects"],
        "allowed_workspaces": prep["allowed_workspaces"],
        "idempotency_key": prep["idempotency_key"],
        "timeout_seconds": prep["timeout_seconds"],
        "max_output_bytes": prep["max_output_bytes"],
        "cancel_check": _make_cancel_check(run.id),
    }
    try:
        output = run_tool_handler(tool, prep["input"], ctx)
        return output, "succeeded", "", False
    except ToolError as exc:
        return failure_output(exc), "failed", exc.code, bool(exc.retryable)
    except Exception as exc:  # noqa: BLE001
        logger.warning("agent_tool_failed tool=%s error=%s", prep["tool_name"], exc.__class__.__name__)
        return (
            failure_output(ToolError("TOOL_INTERNAL_ERROR", "工具执行内部错误")),
            "failed",
            "TOOL_INTERNAL_ERROR",
            False,
        )


def _record_step_result(
    prep: dict,
    output: dict,
    execution_status: str,
    error_code: str,
    retryable_hint: bool,
    duration_ms: int,
) -> dict:
    now = timezone.now()
    with transaction.atomic():
        run = _get_locked_run(prep["run_id"])
        if (
            prep.get("worker_id")
            and not _worker_lease_owned(prep["run_id"], prep["worker_id"])
            and run.status not in {AgentRun.Status.CANCELLED, AgentRun.Status.PAUSED}
        ):
            logger.warning(
                "agent_worker_lease_lost run_id=%s execution_id=%s",
                prep["run_id"],
                prep["execution_id"],
            )
            return {"action": "stop", "run": run}
        step = AgentStep.objects.select_for_update().get(pk=prep["step_id"])
        execution = ToolExecution.objects.select_for_update().select_related(
            "tool_definition"
        ).get(pk=prep["execution_id"])
        tool = execution.tool_definition
        if run.status == AgentRun.Status.CANCELLED:
            execution.status = ToolExecution.Status.CANCELLED
            execution.error_code = "RUN_CANCELLED"
            execution.completed_at = now
            execution.duration_ms = duration_ms
            execution.save()
            step.status = AgentStep.Status.CANCELLED
            step.completed_at = now
            step.save(update_fields=["status", "completed_at", "updated_at"])
            record_event(
                run,
                "tool_cancelled",
                step_id=step.id,
                payload={"execution_id": execution.id, "tool_name": tool.tool_name},
            )
            return {"action": "stop", "run": run}
        if run.status == AgentRun.Status.PAUSED:
            execution.status = ToolExecution.Status.CANCELLED
            execution.error_code = "RUN_PAUSED"
            execution.error_message = "运行已暂停"
            execution.completed_at = now
            execution.duration_ms = duration_ms
            execution.output_redacted = redacted_for_storage(output, tool.max_output_bytes)
            execution.save()
            step.status = AgentStep.Status.PENDING
            step.error = {}
            step.save(update_fields=["status", "error", "updated_at"])
            record_event(
                run,
                "tool_paused",
                step_id=step.id,
                payload={"execution_id": execution.id, "tool_name": tool.tool_name},
            )
            return {"action": "stop", "run": run}

        stored_output = redacted_for_storage(output, tool.max_output_bytes)
        evaluation = evaluate_step(
            step,
            execution_status=execution_status,
            output=output,
            error_code=error_code,
            retryable_hint=retryable_hint,
        )
        step_error = {
            "code": error_code or "CRITERIA_NOT_MET",
            "message": (
                str(output.get("error_message") or "") or "; ".join(evaluation["reasons"])
            )[:500],
            "reasons": evaluation["reasons"][:5],
        }
        # Execution success requires observation/success-criteria success, not
        # only a process exit or a handler return. This keeps failed tests
        # retryable instead of treating them as idempotent replays.
        execution.status = (
            ToolExecution.Status.SUCCEEDED
            if evaluation["ok"]
            else ToolExecution.Status.FAILED
        )
        execution.output_redacted = stored_output
        execution.error_code = "" if evaluation["ok"] else step_error["code"][:60]
        execution.error_message = (
            "" if evaluation["ok"] else step_error["message"][:500]
        )
        execution.completed_at = now
        execution.duration_ms = duration_ms
        execution.save()
        record_event(
            run,
            "tool_finished" if evaluation["ok"] else "tool_failed",
            step_id=step.id,
            payload={
                "execution_id": execution.id,
                "tool_name": tool.tool_name,
                "execution_status": execution_status,
                "error_code": error_code,
                "observation_ok": evaluation["ok"],
                "duration_ms": duration_ms,
            },
        )
        if evaluation["ok"]:
            transition_step(step, AgentStep.Status.SUCCEEDED)
            step.status = AgentStep.Status.SUCCEEDED
            step.output_json = stored_output
            step.error = {}
            step.completed_at = now
            step.save(
                update_fields=["status", "output_json", "error", "completed_at", "updated_at"]
            )
            run.current_step = None
            if run.status == AgentRun.Status.RETRYING:
                transition_run(run, AgentRun.Status.RUNNING)
                run.status = AgentRun.Status.RUNNING
            run.save(update_fields=["current_step", "status", "updated_at"])
            record_event(
                run,
                "step_succeeded",
                step_id=step.id,
                payload={"step_key": step.step_key, "tool_name": step.tool_name},
            )
            return {"action": "continue"}

        can_retry = (
            evaluation["retryable"]
            and step.retry_count < step.max_retries
            and run.retry_count < budget_mod.budget_dict(run)["max_retries"]
        )
        if can_retry and budget_mod.consume_retry(run.id):
            step.retry_count += 1
            transition_step(step, AgentStep.Status.PENDING)
            step.status = AgentStep.Status.PENDING
            step.error = step_error
            step.started_at = None
            step.save(
                update_fields=["status", "error", "retry_count", "started_at", "updated_at"]
            )
            transition_run(run, AgentRun.Status.RETRYING)
            run.status = AgentRun.Status.RETRYING
            run.current_step = None
            run.version += 1
            run.save(update_fields=["status", "current_step", "version", "updated_at"])
            record_event(
                run,
                "step_retry",
                step_id=step.id,
                payload={
                    "step_key": step.step_key,
                    "retry_count": step.retry_count,
                    "error_code": step_error["code"],
                },
            )
            return {"action": "continue"}
        transition_step(step, AgentStep.Status.FAILED)
        step.status = AgentStep.Status.FAILED
        step.error = step_error
        step.output_json = stored_output
        step.completed_at = now
        step.save(update_fields=["status", "error", "output_json", "completed_at", "updated_at"])
        run.current_step = None
        run.save(update_fields=["current_step", "updated_at"])
        record_event(
            run,
            "step_failed",
            step_id=step.id,
            payload={
                "step_key": step.step_key,
                "tool_name": step.tool_name,
                "error_code": step_error["code"],
                "message": step_error["message"][:200],
            },
        )
        return {"action": "failed", "step_id": step.id}


def _record_policy_step_failure(
    run_id: int,
    step_id: int,
    code: str,
    message: str,
) -> AgentRun:
    now = timezone.now()
    with transaction.atomic():
        step = AgentStep.objects.select_for_update().get(pk=step_id)
        if step.status != AgentStep.Status.FAILED:
            step.status = AgentStep.Status.FAILED
            step.error = {"code": code, "message": message[:500]}
            step.completed_at = now
            step.save(update_fields=["status", "error", "completed_at", "updated_at"])
        run = _get_locked_run(run_id)
        record_event(
            run,
            "tool_denied",
            step_id=step.id,
            payload={"code": code, "message": message[:200]},
        )
    return _fail_run(run_id, code, message)


def _handle_failed_step(run_id: int, step_id: int, *, llm_client=None) -> AgentRun:
    run = AgentRun.objects.select_related("owner").get(pk=run_id)
    if run.status in TERMINAL_STATUSES or run.status == AgentRun.Status.PAUSED:
        return run
    policy = ensure_policy(run.owner)
    step = AgentStep.objects.get(pk=step_id)
    error = step.error or {"code": "STEP_FAILED", "message": "步骤失败"}
    if run.autonomy_mode == AgentRun.AutonomyMode.ASSIST:
        return _fail_run(run_id, error.get("code", "STEP_FAILED"), error.get("message", "步骤失败"))
    with transaction.atomic():
        locked = _get_locked_run(run_id)
        if locked.status in TERMINAL_STATUSES or locked.status == AgentRun.Status.PAUSED:
            return locked
        used = budget_mod.used_dict(locked)
        budget = budget_mod.budget_dict(locked)
        can_replan = (
            used["replans"] < budget["max_replans"]
            and used["model_calls"] < budget["max_model_calls"]
            and policy.enabled
            and not policy.kill_switch
        )
        if not can_replan:
            return _fail_run(
                run_id, error.get("code", "STEP_FAILED"), error.get("message", "步骤失败")
            )
        locked.status = AgentRun.Status.PLANNING
        locked.version += 1
        locked.save(update_fields=["status", "version", "updated_at"])
        record_event(
            locked,
            "replan_started",
            step_id=step.id,
            payload={"failed_code": error.get("code", ""), "failed_step": step.step_key},
        )
    return _plan_phase(run_id, llm_client=llm_client, force_replan=True)


def advance_run(
    run_id: int,
    *,
    worker_id: str = "",
    llm_client=None,
    force_replan: bool = False,
) -> AgentRun:
    """Advance one run until it completes/fails/waits/needs no more work."""
    for _ in range(200):
        run = AgentRun.objects.get(pk=run_id)
        if not _worker_lease_owned(run_id, worker_id):
            logger.warning("agent_worker_lease_lost_before_step run_id=%s", run_id)
            return run
        if run.status in TERMINAL_STATUSES or run.status in {
            AgentRun.Status.PAUSED,
            AgentRun.Status.WAITING_APPROVAL,
            AgentRun.Status.READY,
        }:
            return run
        if run.status == AgentRun.Status.QUEUED:
            with transaction.atomic():
                locked = _get_locked_run(run_id)
                if locked.status == AgentRun.Status.QUEUED and locked.plan_version == 0:
                    transition_run(locked, AgentRun.Status.PLANNING)
                    locked.started_at = locked.started_at or timezone.now()
                    locked.version += 1
                    locked.save(
                        update_fields=["status", "started_at", "version", "updated_at"]
                    )
            run = AgentRun.objects.get(pk=run_id)
        if run.status == AgentRun.Status.PLANNING:
            planned = _plan_phase(
                run_id,
                llm_client=llm_client,
                force_replan=force_replan or run.plan_version > 0,
            )
            force_replan = False
            if planned.status in TERMINAL_STATUSES or planned.status in {
                AgentRun.Status.READY,
                AgentRun.Status.PAUSED,
                AgentRun.Status.WAITING_APPROVAL,
            }:
                return planned
            continue
        if run.status not in {AgentRun.Status.RUNNING, AgentRun.Status.RETRYING}:
            return run
        action = _next_action(run_id)
        kind = action["action"]
        if kind == "stop":
            return action["run"]
        if kind == "waiting":
            return action["run"]
        if kind == "complete":
            return _complete_run(run_id)
        if kind == "fail":
            return _fail_run(
                run_id,
                action["code"],
                action["message"],
                status=action.get("status", AgentRun.Status.FAILED),
            )
        if kind == "failed_step":
            handled = _handle_failed_step(run_id, action["step_id"], llm_client=llm_client)
            if handled.status in TERMINAL_STATUSES or handled.status == AgentRun.Status.PAUSED:
                return handled
            continue
        if kind != "execute":
            return _fail_run(run_id, "AGENT_RUNTIME_ERROR", "运行时状态异常")
        prep = _prepare_step(run_id, action["step_id"], worker_id=worker_id)
        if prep["action"] == "stop":
            return prep["run"]
        if prep["action"] == "waiting":
            return prep["run"]
        if prep["action"] == "fail":
            return _fail_run(
                run_id,
                prep["code"],
                prep["message"],
                status=prep.get("status", AgentRun.Status.FAILED),
            )
        if prep["action"] in {"step_invalid", "step_failed"}:
            return _record_policy_step_failure(
                run_id, action["step_id"], prep["code"], prep["message"]
            )
        started = time.monotonic()
        output, execution_status, error_code, retryable = _execute_handler(prep)
        duration_ms = max(0, int((time.monotonic() - started) * 1000))
        outcome = _record_step_result(
            prep, output, execution_status, error_code, retryable, duration_ms
        )
        if outcome["action"] == "stop":
            return outcome["run"]
    return _fail_run(run_id, "AGENT_RUNTIME_ERROR", "执行循环超过最大迭代次数")


__all__ = [
    "create_run",
    "get_run",
    "cancel_run",
    "pause_run",
    "resume_run",
    "request_manual_replan",
    "kill_switch",
    "advance_run",
    "TERMINAL_STATUSES",
    "ACTIVE_STATUSES",
]
