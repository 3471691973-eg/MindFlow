"""Per-run budget, deadline and model-call accounting."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from .models import AgentRun

USED_KEYS = (
    "tool_calls",
    "model_calls",
    "tokens",
    "prompt_tokens",
    "completion_tokens",
    "retries",
    "replans",
)


class BudgetExceeded(Exception):
    code = "AGENT_BUDGET_EXCEEDED"

    def __init__(self, message: str = "Agent 执行预算已耗尽"):
        self.message = message
        super().__init__(message)


class DeadlineExceeded(Exception):
    code = "AGENT_DEADLINE_EXCEEDED"

    def __init__(self, message: str = "Agent 运行已超过截止时间"):
        self.message = message
        super().__init__(message)


class RunStopped(Exception):
    def __init__(self, status: str, message: str = "运行已停止"):
        self.status = status
        self.message = message
        super().__init__(message)


def used_dict(run: AgentRun) -> dict:
    used = {key: 0 for key in USED_KEYS}
    matched = run.budget_used if isinstance(run.budget_used, dict) else {}
    for key in USED_KEYS:
        value = matched.get(key, 0)
        used[key] = value if isinstance(value, int) and not isinstance(value, bool) else 0
    return used


def budget_dict(run: AgentRun) -> dict:
    budget = run.execution_budget if isinstance(run.execution_budget, dict) else {}
    return {
        "max_tool_calls": int(budget.get("max_tool_calls", 15)),
        "max_model_calls": int(budget.get("max_model_calls", 8)),
        "max_tokens": int(budget.get("max_tokens", 20000)),
        "max_execution_seconds": int(budget.get("max_execution_seconds", 600)),
        "max_retries": int(budget.get("max_retries", 2)),
        "max_replans": int(budget.get("max_replans", 2)),
    }


def _elapsed(run: AgentRun, now) -> float:
    start = run.started_at or run.created_at
    if start is None:
        return 0.0
    return max(0.0, (now - start).total_seconds())


def check_run_active(run: AgentRun, now=None) -> None:
    if run.status in {
        AgentRun.Status.CANCELLED,
        AgentRun.Status.FAILED,
        AgentRun.Status.COMPLETED,
        AgentRun.Status.EXPIRED,
    }:
        raise RunStopped(run.status, "运行已结束")
    if run.status == AgentRun.Status.PAUSED:
        raise RunStopped(run.status, "运行已暂停")


def check_deadline_and_limits(run: AgentRun, now=None) -> None:
    now = now or timezone.now()
    if run.deadline is not None and now >= run.deadline:
        raise DeadlineExceeded()
    budget = budget_dict(run)
    if _elapsed(run, now) > budget["max_execution_seconds"]:
        raise BudgetExceeded("Agent 运行时间超过预算")
    if run.deadline is not None:
        remaining = (run.deadline - now).total_seconds()
        # Deadline cannot be satisfied within remaining execution budget check.
        if remaining <= 0:
            raise DeadlineExceeded()


def reserve_model_call(run_id: int) -> dict:
    with transaction.atomic():
        run = AgentRun.objects.select_for_update().get(pk=run_id)
        check_run_active(run)
        check_deadline_and_limits(run)
        budget = budget_dict(run)
        used = used_dict(run)
        if used["model_calls"] >= budget["max_model_calls"]:
            raise BudgetExceeded("模型调用次数超过预算")
        if used["tokens"] >= budget["max_tokens"]:
            raise BudgetExceeded("Token 消耗超过预算")
        used["model_calls"] += 1
        run.budget_used = used
        run.save(update_fields=["budget_used", "updated_at"])
        return used


def record_model_usage(run_id: int, response) -> dict:
    with transaction.atomic():
        run = AgentRun.objects.select_for_update().get(pk=run_id)
        used = used_dict(run)
        tokens = getattr(response, "total_tokens", None)
        if isinstance(tokens, int) and tokens > 0:
            used["tokens"] += tokens
        prompt_tokens = getattr(response, "prompt_tokens", None)
        if isinstance(prompt_tokens, int) and prompt_tokens > 0:
            used["prompt_tokens"] += prompt_tokens
        completion_tokens = getattr(response, "completion_tokens", None)
        if isinstance(completion_tokens, int) and completion_tokens > 0:
            used["completion_tokens"] += completion_tokens
        run.budget_used = used
        run.save(update_fields=["budget_used", "updated_at"])
        return used


def check_tool_budget(run: AgentRun, now=None) -> None:
    now = now or timezone.now()
    check_run_active(run)
    check_deadline_and_limits(run)
    budget = budget_dict(run)
    used = used_dict(run)
    if used["tool_calls"] >= budget["max_tool_calls"]:
        raise BudgetExceeded("工具调用次数超过预算")
    if used["tokens"] > budget["max_tokens"]:
        raise BudgetExceeded("Token 消耗超过预算")


def consume_tool_call(run_id: int) -> dict:
    with transaction.atomic():
        run = AgentRun.objects.select_for_update().get(pk=run_id)
        check_tool_budget(run)
        used = used_dict(run)
        used["tool_calls"] += 1
        run.budget_used = used
        run.save(update_fields=["budget_used", "updated_at"])
        return used


def consume_retry(run_id: int) -> bool:
    with transaction.atomic():
        run = AgentRun.objects.select_for_update().get(pk=run_id)
        budget = budget_dict(run)
        used = used_dict(run)
        if used["retries"] >= budget["max_retries"]:
            return False
        used["retries"] += 1
        run.budget_used = used
        run.retry_count = run.retry_count + 1
        run.save(update_fields=["budget_used", "retry_count", "updated_at"])
        return True


def consume_replan(run_id: int) -> bool:
    with transaction.atomic():
        run = AgentRun.objects.select_for_update().get(pk=run_id)
        budget = budget_dict(run)
        used = used_dict(run)
        if used["replans"] >= budget["max_replans"]:
            return False
        used["replans"] += 1
        run.budget_used = used
        run.replan_count = run.replan_count + 1
        run.save(update_fields=["budget_used", "replan_count", "updated_at"])
        return True


__all__ = [
    "BudgetExceeded",
    "DeadlineExceeded",
    "RunStopped",
    "used_dict",
    "budget_dict",
    "check_run_active",
    "check_deadline_and_limits",
    "reserve_model_call",
    "record_model_usage",
    "check_tool_budget",
    "consume_tool_call",
    "consume_retry",
    "consume_replan",
]
