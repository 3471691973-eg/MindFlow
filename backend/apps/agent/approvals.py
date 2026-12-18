"""Approval lifecycle: bound to tool, parameters hash and policy version."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common import error_codes
from apps.common.exceptions import AppError

from .events import record_event
from .models import (
    AgentPlan,
    AgentRun,
    AgentStep,
    ApprovalRequest,
    ToolDefinition,
    ToolGrant,
)
from .redaction import redact
from .schema import input_hash


def request_approval(
    run: AgentRun,
    step: AgentStep,
    tool: ToolDefinition,
    input_data: dict,
    *,
    policy,
    reason: str,
) -> ApprovalRequest:
    now = timezone.now()
    expires_at = now + timedelta(seconds=settings.AGENT_APPROVAL_TTL_SECONDS)
    plan_version = (
        AgentPlan.objects.filter(pk=step.plan_id)
        .values_list("version", flat=True)
        .first()
        or run.plan_version
    )
    grant = ToolGrant.objects.filter(owner=run.owner, tool_definition=tool).first()
    with transaction.atomic():
        # Supersede any earlier pending approval for the same step.
        ApprovalRequest.objects.filter(
            owner=run.owner,
            agent_step=step,
            status=ApprovalRequest.Status.PENDING,
        ).update(status=ApprovalRequest.Status.CANCELLED, updated_at=now)
        approval = ApprovalRequest.objects.create(
            owner=run.owner,
            agent_run=run,
            agent_step=step,
            tool_name=tool.tool_name,
            operation_summary=f"{tool.display_name}（{tool.tool_name}，风险 {tool.risk_level}）",
            risk_level=tool.risk_level,
            reason=(reason or "")[:500],
            input_preview=redact(input_data),
            input_json=input_data,
            input_hash=input_hash(input_data),
            policy_version=policy.version,
            plan_version=plan_version,
            grant=grant,
            grant_version=grant.version if grant else 0,
            status=ApprovalRequest.Status.PENDING,
            expires_at=expires_at,
        )
        step.status = AgentStep.Status.WAITING_APPROVAL
        step.save(update_fields=["status", "version", "completed_at"])
    record_event(
        run,
        "approval_requested",
        step_id=step.id,
        payload={
            "approval_id": approval.id,
            "tool_name": tool.tool_name,
            "risk_level": tool.risk_level,
            "reason": reason,
            "expires_at": expires_at.isoformat(),
        },
    )
    return approval


def approval_is_valid(
    approval: ApprovalRequest,
    *,
    user,
    run_id: int | None,
    step_id: int | None,
    tool_name: str,
    input_data: dict,
    policy_version: int,
    plan_version: int | None = None,
    grant: ToolGrant | None = None,
    now=None,
) -> bool:
    if approval is None or approval.owner_id != user.id:
        return False
    if approval.status != ApprovalRequest.Status.APPROVED:
        return False
    now = now or timezone.now()
    if approval.expires_at is not None and approval.expires_at <= now:
        return False
    if approval.tool_name != tool_name:
        return False
    if approval.input_hash != input_hash(input_data):
        return False
    if approval.input_json != input_data:
        return False
    if approval.policy_version != policy_version:
        return False
    if plan_version is not None and approval.plan_version != plan_version:
        return False
    if grant is not None:
        if approval.grant_id != grant.id or approval.grant_version != grant.version:
            return False
    elif approval.grant_id is not None:
        current_grant = ToolGrant.objects.filter(pk=approval.grant_id).first()
        if current_grant is None or current_grant.version != approval.grant_version:
            return False
    if run_id is not None and approval.agent_run_id != run_id:
        return False
    if step_id is not None and approval.agent_step_id != step_id:
        return False
    return True


def _get_owned(user, approval_id: int) -> ApprovalRequest:
    approval = ApprovalRequest.objects.filter(owner=user, id=approval_id).first()
    if approval is None:
        raise AppError(
            code=error_codes.AGENT_APPROVAL_NOT_FOUND,
            message="审批请求不存在",
            status=404,
        )
    return approval


def approve_request(user, approval_id: int, *, note: str = "") -> ApprovalRequest:
    approval = _get_owned(user, approval_id)
    now = timezone.now()
    with transaction.atomic():
        approval = ApprovalRequest.objects.select_for_update().get(pk=approval.pk)
        if approval.status != ApprovalRequest.Status.PENDING:
            raise AppError(
                code=error_codes.AGENT_APPROVAL_STATE_INVALID,
                message="该审批已处理或已失效",
                status=409,
            )
        if approval.expires_at is not None and approval.expires_at <= now:
            approval.status = ApprovalRequest.Status.EXPIRED
            approval.save(update_fields=["status", "updated_at"])
            raise AppError(
                code=error_codes.AGENT_APPROVAL_STATE_INVALID,
                message="该审批已过期",
                status=409,
            )
        from .policies import ensure_policy

        policy = ensure_policy(user)
        if policy.kill_switch or not policy.enabled:
            raise AppError(
                code=error_codes.AGENT_KILL_SWITCH,
                message="Kill Switch 已开启或 Agent 已停用，不能批准执行",
                status=409,
            )
        run = AgentRun.objects.select_for_update().get(pk=approval.agent_run_id)
        step = AgentStep.objects.select_for_update().get(pk=approval.agent_step_id)
        if run.status in {
            AgentRun.Status.CANCELLED,
            AgentRun.Status.FAILED,
            AgentRun.Status.COMPLETED,
            AgentRun.Status.EXPIRED,
        }:
            raise AppError(
                code=error_codes.AGENT_APPROVAL_STATE_INVALID,
                message="关联运行已结束，审批失效",
                status=409,
            )
        # Verify the tool/grant/scope still allow this operation under current policy.
        from .policies import can_execute
        from .models import ToolDefinition

        tool = ToolDefinition.objects.filter(tool_name=approval.tool_name).first()
        if tool is None:
            raise AppError(
                code=error_codes.AGENT_TOOL_NOT_FOUND,
                message="工具不存在",
                status=404,
            )
        current_plan_version = (
            AgentPlan.objects.filter(pk=step.plan_id)
            .values_list("version", flat=True)
            .first()
            or run.plan_version
        )
        current_grant = ToolGrant.objects.filter(owner=user, tool_definition=tool).first()
        if (
            approval.plan_version != current_plan_version
            or approval.grant_id != (current_grant.id if current_grant else None)
            or approval.grant_version != (current_grant.version if current_grant else 0)
        ):
            approval.status = ApprovalRequest.Status.CANCELLED
            approval.rejection_reason = "计划版本或工具授权版本已变化，审批失效"[:500]
            approval.decided_at = now
            approval.save(
                update_fields=["status", "rejection_reason", "decided_at", "updated_at"]
            )
            raise AppError(
                code=error_codes.AGENT_APPROVAL_STATE_INVALID,
                message="计划版本或工具授权版本已变化，请重新审批",
                status=409,
            )
        decision = can_execute(
            user,
            tool,
            approval.input_json,
            policy=policy,
            approval=None,
            execution=True,
        )
        if decision["denied"]:
            approval.status = ApprovalRequest.Status.CANCELLED
            approval.rejection_reason = f"授权已失效：{decision['reason']}"[:500]
            approval.decided_at = now
            approval.save(update_fields=["status", "rejection_reason", "decided_at", "updated_at"])
            raise AppError(
                code=error_codes.AGENT_TOOL_DENIED,
                message=f"当前授权不允许执行：{decision['reason']}",
                status=409,
            )
        approval.status = ApprovalRequest.Status.APPROVED
        approval.decided_at = now
        approval.decided_by = user
        approval.rejection_reason = (note or "")[:500]
        approval.save(
            update_fields=["status", "decided_at", "decided_by", "rejection_reason", "updated_at"]
        )
        step.status = AgentStep.Status.PENDING
        step.save(update_fields=["status", "updated_at"])
        run.status = AgentRun.Status.RUNNING
        run.version += 1
        run.save(update_fields=["status", "version", "updated_at"])
    record_event(
        run,
        "approval_approved",
        step_id=step.id,
        payload={"approval_id": approval.id, "tool_name": approval.tool_name},
    )
    from .runtime.jobs import enqueue_run_job

    enqueue_run_job(run, job_type="advance")
    return approval


def reject_request(user, approval_id: int, *, reason: str = "") -> ApprovalRequest:
    approval = _get_owned(user, approval_id)
    now = timezone.now()
    with transaction.atomic():
        approval = ApprovalRequest.objects.select_for_update().get(pk=approval.pk)
        if approval.status != ApprovalRequest.Status.PENDING:
            raise AppError(
                code=error_codes.AGENT_APPROVAL_STATE_INVALID,
                message="该审批已处理或已失效",
                status=409,
            )
        if approval.expires_at is not None and approval.expires_at <= now:
            approval.status = ApprovalRequest.Status.EXPIRED
            approval.save(update_fields=["status", "updated_at"])
            raise AppError(
                code=error_codes.AGENT_APPROVAL_STATE_INVALID,
                message="该审批已过期",
                status=409,
            )
        run = AgentRun.objects.select_for_update().get(pk=approval.agent_run_id)
        step = AgentStep.objects.select_for_update().get(pk=approval.agent_step_id)
        approval.status = ApprovalRequest.Status.REJECTED
        approval.decided_at = now
        approval.decided_by = user
        approval.rejection_reason = (reason or "用户拒绝")[:500]
        approval.save(
            update_fields=["status", "decided_at", "decided_by", "rejection_reason", "updated_at"]
        )
        step.status = AgentStep.Status.FAILED
        step.error = {
            "code": "APPROVAL_REJECTED",
            "message": approval.rejection_reason,
        }
        step.completed_at = now
        step.save(update_fields=["status", "error", "completed_at", "updated_at"])
        AgentStep.objects.filter(
            agent_run=run,
            status__in=[AgentStep.Status.PENDING, AgentStep.Status.WAITING_APPROVAL],
        ).update(status=AgentStep.Status.CANCELLED, updated_at=now)
        run.status = AgentRun.Status.FAILED
        run.error = {"code": "APPROVAL_REJECTED", "message": "用户拒绝操作，已停止执行"}
        run.completed_at = now
        run.version += 1
        run.save(update_fields=["status", "error", "completed_at", "version", "updated_at"])
    record_event(
        run,
        "approval_rejected",
        step_id=step.id,
        payload={"approval_id": approval.id, "reason": approval.rejection_reason},
    )
    from .runtime.jobs import cancel_run_jobs

    cancel_run_jobs(run)
    return approval


def expire_stale_approvals(now=None) -> int:
    now = now or timezone.now()
    stale = list(
        ApprovalRequest.objects.filter(
            status=ApprovalRequest.Status.PENDING, expires_at__lte=now
        )
    )
    count = 0
    for approval in stale:
        with transaction.atomic():
            locked = ApprovalRequest.objects.select_for_update().get(pk=approval.pk)
            if locked.status != ApprovalRequest.Status.PENDING:
                continue
            locked.status = ApprovalRequest.Status.EXPIRED
            locked.save(update_fields=["status", "updated_at"])
            run = AgentRun.objects.select_for_update().filter(pk=locked.agent_run_id).first()
            step = AgentStep.objects.select_for_update().filter(pk=locked.agent_step_id).first()
            if step and step.status == AgentStep.Status.WAITING_APPROVAL:
                step.status = AgentStep.Status.FAILED
                step.error = {"code": "APPROVAL_EXPIRED", "message": "审批已过期"}
                step.completed_at = now
                step.save(update_fields=["status", "error", "completed_at", "updated_at"])
            if run and run.status == AgentRun.Status.WAITING_APPROVAL:
                run.status = AgentRun.Status.EXPIRED
                run.error = {"code": "APPROVAL_EXPIRED", "message": "审批超时未处理"}
                run.completed_at = now
                run.version += 1
                run.save(update_fields=["status", "error", "completed_at", "version", "updated_at"])
                record_event(
                    run,
                    "approval_expired",
                    step_id=step.id if step else None,
                    payload={"approval_id": locked.id},
                )
            count += 1
    return count


def revoke_pending_for_tool(user, tool_name: str, reason: str = "工具授权已撤销") -> int:
    now = timezone.now()
    approvals = ApprovalRequest.objects.filter(
        owner=user,
        tool_name=tool_name,
        status__in=[ApprovalRequest.Status.PENDING, ApprovalRequest.Status.APPROVED],
    ).select_related("agent_step", "agent_run")
    count = 0
    for approval in approvals:
        with transaction.atomic():
            locked = ApprovalRequest.objects.select_for_update().get(pk=approval.pk)
            if locked.status not in {
                ApprovalRequest.Status.PENDING,
                ApprovalRequest.Status.APPROVED,
            }:
                continue
            locked.status = ApprovalRequest.Status.CANCELLED
            locked.rejection_reason = reason[:500]
            locked.decided_at = now
            locked.save(update_fields=["status", "rejection_reason", "decided_at", "updated_at"])
            count += 1
            step = AgentStep.objects.select_for_update().filter(pk=locked.agent_step_id).first()
            if step:
                if step.status in {
                    AgentStep.Status.PENDING,
                    AgentStep.Status.WAITING_APPROVAL,
                }:
                    step.status = AgentStep.Status.FAILED
                    step.error = {"code": "GRANT_REVOKED", "message": reason}
                    step.completed_at = now
                    step.save(update_fields=["status", "error", "completed_at", "updated_at"])
                run = AgentRun.objects.select_for_update().filter(pk=locked.agent_run_id).first()
                if run and run.status not in {
                    AgentRun.Status.COMPLETED,
                    AgentRun.Status.FAILED,
                    AgentRun.Status.CANCELLED,
                    AgentRun.Status.EXPIRED,
                }:
                    run.status = AgentRun.Status.FAILED
                    run.error = {"code": "GRANT_REVOKED", "message": reason}
                    run.completed_at = now
                    run.version += 1
                    run.save(
                        update_fields=["status", "error", "completed_at", "version", "updated_at"]
                    )
                    record_event(
                        run,
                        "grant_revoked_blocked",
                        step_id=step.id,
                        payload={"tool_name": tool_name, "reason": reason},
                    )
    return count


__all__ = [
    "request_approval",
    "approval_is_valid",
    "approve_request",
    "reject_request",
    "expire_stale_approvals",
    "revoke_pending_for_tool",
]
