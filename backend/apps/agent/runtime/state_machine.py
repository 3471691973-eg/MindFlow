"""Strict AgentRun / AgentStep state transitions."""

from __future__ import annotations

from apps.common import error_codes
from apps.common.exceptions import AppError

from ..models import AgentRun, AgentStep

RUN_TRANSITIONS: dict[str, set[str]] = {
    AgentRun.Status.QUEUED: {
        AgentRun.Status.PLANNING,
        AgentRun.Status.CANCELLED,
        AgentRun.Status.PAUSED,
        AgentRun.Status.FAILED,
        AgentRun.Status.EXPIRED,
    },
    AgentRun.Status.PLANNING: {
        AgentRun.Status.READY,
        AgentRun.Status.RUNNING,
        AgentRun.Status.FAILED,
        AgentRun.Status.CANCELLED,
        AgentRun.Status.EXPIRED,
        AgentRun.Status.PAUSED,
    },
    AgentRun.Status.READY: {
        AgentRun.Status.RUNNING,
        AgentRun.Status.CANCELLED,
        AgentRun.Status.PAUSED,
        AgentRun.Status.EXPIRED,
        AgentRun.Status.FAILED,
    },
    AgentRun.Status.RUNNING: {
        AgentRun.Status.WAITING_APPROVAL,
        AgentRun.Status.RETRYING,
        AgentRun.Status.COMPLETED,
        AgentRun.Status.FAILED,
        AgentRun.Status.CANCELLED,
        AgentRun.Status.PAUSED,
        AgentRun.Status.PLANNING,
        AgentRun.Status.EXPIRED,
    },
    AgentRun.Status.PAUSED: {
        AgentRun.Status.RUNNING,
        AgentRun.Status.CANCELLED,
        AgentRun.Status.QUEUED,
    },
    AgentRun.Status.WAITING_APPROVAL: {
        AgentRun.Status.RUNNING,
        AgentRun.Status.FAILED,
        AgentRun.Status.CANCELLED,
        AgentRun.Status.EXPIRED,
    },
    AgentRun.Status.RETRYING: {
        AgentRun.Status.RUNNING,
        AgentRun.Status.FAILED,
        AgentRun.Status.CANCELLED,
        AgentRun.Status.PAUSED,
        AgentRun.Status.PLANNING,
        AgentRun.Status.EXPIRED,
    },
    AgentRun.Status.COMPLETED: set(),
    AgentRun.Status.FAILED: set(),
    AgentRun.Status.CANCELLED: set(),
    AgentRun.Status.EXPIRED: set(),
}

STEP_TRANSITIONS: dict[str, set[str]] = {
    AgentStep.Status.PENDING: {
        AgentStep.Status.RUNNING,
        AgentStep.Status.WAITING_APPROVAL,
        AgentStep.Status.SKIPPED,
        AgentStep.Status.CANCELLED,
        AgentStep.Status.FAILED,
    },
    AgentStep.Status.RUNNING: {
        AgentStep.Status.SUCCEEDED,
        AgentStep.Status.FAILED,
        AgentStep.Status.PENDING,
        AgentStep.Status.WAITING_APPROVAL,
        AgentStep.Status.CANCELLED,
    },
    AgentStep.Status.WAITING_APPROVAL: {
        AgentStep.Status.PENDING,
        AgentStep.Status.RUNNING,
        AgentStep.Status.FAILED,
        AgentStep.Status.CANCELLED,
    },
    AgentStep.Status.SUCCEEDED: set(),
    AgentStep.Status.FAILED: {AgentStep.Status.PENDING, AgentStep.Status.CANCELLED},
    AgentStep.Status.SKIPPED: set(),
    AgentStep.Status.CANCELLED: set(),
}


def transition_run(run: AgentRun, target: str, *, check: bool = True) -> AgentRun:
    if run.status == target:
        return run
    if check and target not in RUN_TRANSITIONS.get(run.status, set()):
        raise AppError(
            code=error_codes.AGENT_RUN_STATE_INVALID,
            message=f"AgentRun 不允许从 {run.status} 转换到 {target}",
            status=409,
        )
    run.status = target
    return run


def transition_step(step: AgentStep, target: str, *, check: bool = True) -> AgentStep:
    if step.status == target:
        return step
    if check and target not in STEP_TRANSITIONS.get(step.status, set()):
        raise AppError(
            code=error_codes.AGENT_RUN_STATE_INVALID,
            message=f"AgentStep 不允许从 {step.status} 转换到 {target}",
            status=409,
        )
    step.status = target
    return step
