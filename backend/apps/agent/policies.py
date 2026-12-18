"""Agent policy, tool grants, risk and approval decisions (server authoritative)."""

from __future__ import annotations

import re
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.projects.models import Project
from apps.tasks.models import Task

from .models import (
    RISK_ORDER,
    AgentPolicy,
    AgentProfile,
    AgentRun,
    ToolDefinition,
    ToolGrant,
)
from .schema import input_hash

WORKSPACE_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def ensure_policy(user) -> AgentPolicy:
    policy, _ = AgentPolicy.objects.get_or_create(owner=user)
    AgentProfile.objects.get_or_create(owner=user)
    return policy


def ensure_profile(user) -> AgentProfile:
    profile, _ = AgentProfile.objects.get_or_create(owner=user)
    ensure_policy(user)
    return profile


def policy_snapshot(policy: AgentPolicy) -> dict:
    return {
        "id": policy.id,
        "version": policy.version,
        "enabled": policy.enabled,
        "autonomy_mode": policy.autonomy_mode,
        "default_risk_policy": policy.default_risk_policy,
        "max_risk_level": policy.max_risk_level,
        "max_tool_calls": policy.max_tool_calls,
        "max_model_calls": policy.max_model_calls,
        "max_total_tokens": policy.max_total_tokens,
        "max_execution_seconds": policy.max_execution_seconds,
        "max_retries": policy.max_retries,
        "max_replans": policy.max_replans,
        "allowed_projects": list(policy.allowed_projects or []),
        "allowed_workspaces": list(policy.allowed_workspaces or []),
        "proactive_enabled": policy.proactive_enabled,
        "kill_switch": policy.kill_switch,
    }


def default_budget(policy: AgentPolicy) -> dict:
    return {
        "max_tool_calls": policy.max_tool_calls,
        "max_model_calls": policy.max_model_calls,
        "max_tokens": policy.max_total_tokens,
        "max_execution_seconds": policy.max_execution_seconds,
        "max_retries": policy.max_retries,
        "max_replans": policy.max_replans,
    }


def merge_budget(policy: AgentPolicy, requested: dict | None) -> tuple[dict, list[str]]:
    errors: list[str] = []
    caps = default_budget(policy)
    result = dict(caps)
    if not isinstance(requested, dict):
        if requested not in (None, {}):
            errors.append("budget 必须是对象")
        return result, errors
    for key, cap in caps.items():
        if key in requested and requested[key] is not None:
            value = requested[key]
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                errors.append(f"budget.{key} 必须是正整数")
                continue
            result[key] = min(value, cap)
    return result, errors


def _int_set(values) -> set[int]:
    result = set()
    for value in values or []:
        try:
            result.add(int(value))
        except (TypeError, ValueError):
            continue
    return result


def _workspace_list_valid(values) -> bool:
    return isinstance(values, list) and all(
        isinstance(v, str) and WORKSPACE_NAME_RE.fullmatch(v) for v in values
    )


def _decision(
    *,
    action: str,
    allowed: bool,
    requires_approval: bool,
    denied: bool,
    reason: str,
    risk_level: str,
    policy: AgentPolicy,
    grant: ToolGrant | None = None,
) -> dict:
    return {
        "action": action,
        "allowed": allowed,
        "requires_approval": requires_approval,
        "denied": denied,
        "reason": reason,
        "risk_level": risk_level,
        "policy_version": policy.version,
        "grant_id": grant.id if grant else None,
        "approval_mode": grant.approval_mode if grant else None,
    }


def _deny(risk: str, reason: str, policy: AgentPolicy, grant: ToolGrant | None = None) -> dict:
    return _decision(
        action="denied",
        allowed=False,
        requires_approval=False,
        denied=True,
        reason=reason,
        risk_level=risk,
        policy=policy,
        grant=grant,
    )


def _check_scope(user, tool: ToolDefinition, input_data: dict, grant: ToolGrant) -> str | None:
    if not isinstance(input_data, dict):
        return "工具输入必须是对象"
    if tool.category in {"project", "task"}:
        allowed_projects = _int_set(grant.allowed_projects)
        if not allowed_projects:
            return "未授权任何项目范围"
        project_id = input_data.get("project_id")
        if project_id is not None:
            if not isinstance(project_id, int) or isinstance(project_id, bool):
                return "project_id 非法"
            if project_id not in allowed_projects:
                return "项目不在授权范围内"
        if tool.tool_name in {
            "project.get",
            "project.read_overview",
            "project.list_documents",
        } and project_id is None:
            return "该工具需要指定 project_id"
        task_id = input_data.get("task_id")
        if task_id is not None:
            if not isinstance(task_id, int) or isinstance(task_id, bool):
                return "task_id 非法"
            task = Task.objects.filter(
                user=user, id=task_id, deleted_at__isnull=True
            ).only("id", "project_id").first()
            if task is None:
                return "任务不存在或无权访问"
            if task.project_id is None or task.project_id not in allowed_projects:
                return "任务所属项目不在授权范围内"
    if tool.category in {"document", "workspace", "test", "git"} or "workspace" in input_data:
        allowed_workspaces = grant.allowed_workspaces or []
        if not allowed_workspaces:
            return "未授权任何工作区范围"
        if not _workspace_list_valid(allowed_workspaces):
            return "工作区授权配置非法"
        if "workspace" in input_data or tool.tool_name not in {"test.list_registered", "test.get_result"}:
            workspace = input_data.get("workspace")
            if not isinstance(workspace, str) or not workspace:
                return "缺少 workspace"
            if workspace not in allowed_workspaces:
                return "工作区不在授权范围内"
    return None


def can_execute(
    user,
    tool: ToolDefinition,
    input_data: dict,
    *,
    policy: AgentPolicy | None = None,
    grant: ToolGrant | None = None,
    approval=None,
    execution: bool = True,
    now=None,
) -> dict:
    """Evaluate whether the user may execute a tool with the given input.

    Always re-reads policy/grant from DB unless supplied. Model output never
    changes risk level, scope, approval requirement or budget.
    """
    now = now or timezone.now()
    policy = policy or ensure_policy(user)
    risk = tool.risk_level if tool.risk_level in RISK_ORDER else "L3"
    if not getattr(settings, "AGENT_ENABLED", True):
        return _deny(risk, "Agent 功能未启用", policy, grant)
    if not policy.enabled:
        return _deny(risk, "Agent 策略已停用", policy, grant)
    if policy.kill_switch:
        return _deny(risk, "用户 Kill Switch 已开启", policy, grant)
    if not tool.enabled:
        return _deny(risk, "工具未启用", policy, grant)
    if grant is None:
        grant = (
            ToolGrant.objects.select_related("tool_definition")
            .filter(owner=user, tool_definition=tool)
            .first()
        )
    if grant is None:
        return _deny(risk, "默认拒绝：未授权该工具", policy, None)
    if not grant.enabled or grant.revoked_at is not None:
        return _deny(risk, "工具授权已禁用或撤销", policy, grant)
    if grant.expires_at is not None and grant.expires_at <= now:
        return _deny(risk, "工具授权已过期", policy, grant)
    if grant.allowed_operations and tool.tool_name not in grant.allowed_operations:
        return _deny(risk, "工具不在 allowed_operations 范围内", policy, grant)
    if RISK_ORDER[risk] > RISK_ORDER.get(policy.max_risk_level, 0):
        return _deny(risk, "风险等级高于 Agent 策略上限", policy, grant)
    if RISK_ORDER[risk] > RISK_ORDER.get(grant.max_risk_level, 0):
        return _deny(risk, "风险等级高于工具授权上限", policy, grant)
    scope_error = _check_scope(user, tool, input_data or {}, grant)
    if scope_error:
        return _deny(risk, scope_error, policy, grant)
    if execution and policy.autonomy_mode == "assist":
        return _deny(risk, "Assist 模式仅规划，不执行工具", policy, grant)

    risk_policy = policy.default_risk_policy
    mode = policy.autonomy_mode
    if risk == "L3" and risk_policy == "deny_high":
        return _deny(risk, "高风险操作被策略禁止", policy, grant)

    requires_approval = False
    if risk == "L3":
        requires_approval = True
    elif risk == "L2":
        if risk_policy in {"approve_all", "deny_high"}:
            requires_approval = True
        elif risk_policy == "auto_low":
            requires_approval = mode != "autonomous"
        elif risk_policy == "approve_high":
            requires_approval = False
    elif risk == "L1":
        requires_approval = risk_policy == "approve_all"
    if tool.requires_approval or grant.approval_mode == "always":
        requires_approval = True

    # A valid, parameter-bound approval can satisfy approval requirement.
    if requires_approval and approval is not None:
        from .approvals import approval_is_valid

        if approval_is_valid(
            approval,
            user=user,
            run_id=None,
            step_id=None,
            tool_name=tool.tool_name,
            input_data=input_data,
            policy_version=policy.version,
            grant=grant,
        ):
            return _decision(
                action="allowed",
                allowed=True,
                requires_approval=False,
                denied=False,
                reason="已获用户审批",
                risk_level=risk,
                policy=policy,
                grant=grant,
            )
    if requires_approval:
        return _decision(
            action="requires_approval",
            allowed=False,
            requires_approval=True,
            denied=False,
            reason="操作需要用户审批",
            risk_level=risk,
            policy=policy,
            grant=grant,
        )
    return _decision(
        action="allowed",
        allowed=True,
        requires_approval=False,
        denied=False,
        reason="策略允许自动执行",
        risk_level=risk,
        policy=policy,
        grant=grant,
    )


def create_or_update_grant(user, data: dict, *, grant: ToolGrant | None = None) -> ToolGrant:
    tool_name = data.get("tool_name")
    tool_id = data.get("tool_definition_id")
    if grant is None:
        tool = None
        if tool_id is not None:
            tool = ToolDefinition.objects.filter(id=tool_id).first()
        elif tool_name:
            tool = ToolDefinition.objects.filter(tool_name=tool_name).first()
        if tool is None:
            raise AppError(
                code=error_codes.AGENT_TOOL_NOT_FOUND,
                message="工具不存在",
                status=404,
            )
    else:
        tool = grant.tool_definition

    def _validate_projects(values):
        if values is None:
            return grant.allowed_projects if grant else []
        if not isinstance(values, list):
            raise AppError(code=error_codes.VALIDATION_ERROR, message="allowed_projects 必须是数组", status=400)
        ids = []
        for raw in values:
            try:
                pid = int(raw)
            except (TypeError, ValueError):
                raise AppError(code=error_codes.VALIDATION_ERROR, message="allowed_projects 包含非法 ID", status=400)
            if not pid or not Project.objects.filter(
                user=user, id=pid, deleted_at__isnull=True
            ).exists():
                raise AppError(code=error_codes.VALIDATION_ERROR, message="allowed_projects 包含无权项目", status=400)
            if pid not in ids:
                ids.append(pid)
        return ids

    def _validate_workspaces(values):
        if values is None:
            return grant.allowed_workspaces if grant else []
        if not _workspace_list_valid(values):
            raise AppError(code=error_codes.VALIDATION_ERROR, message="allowed_workspaces 格式非法", status=400)
        return list(dict.fromkeys(values))

    max_risk = data.get("max_risk_level", grant.max_risk_level if grant else "L1")
    if max_risk not in RISK_ORDER:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="max_risk_level 非法", status=400)
    approval_mode = data.get("approval_mode", grant.approval_mode if grant else "inherit")
    if approval_mode not in {"inherit", "always", "auto"}:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="approval_mode 非法", status=400)
    expires_at = data.get("expires_at", grant.expires_at if grant else None)
    if isinstance(expires_at, str):
        from django.utils.dateparse import parse_datetime

        expires_at = parse_datetime(expires_at)
    if expires_at is not None and timezone.is_naive(expires_at):
        expires_at = timezone.make_aware(expires_at, timezone.utc)
    operations = data.get("allowed_operations", grant.allowed_operations if grant else [])
    if not isinstance(operations, list) or any(not isinstance(x, str) for x in operations):
        raise AppError(code=error_codes.VALIDATION_ERROR, message="allowed_operations 必须是字符串数组", status=400)
    if operations and tool.tool_name not in operations:
        operations = list(dict.fromkeys([*operations, tool.tool_name]))
    values = {
        "enabled": bool(data.get("enabled", grant.enabled if grant else True)),
        "revoked_at": None if data.get("enabled", True) else grant.revoked_at if grant else None,
        "allowed_projects": _validate_projects(data.get("allowed_projects")),
        "allowed_workspaces": _validate_workspaces(data.get("allowed_workspaces")),
        "allowed_operations": operations,
        "max_risk_level": max_risk,
        "approval_mode": approval_mode,
        "expires_at": expires_at,
    }
    if grant is None:
        grant = ToolGrant.objects.create(owner=user, tool_definition=tool, **values)
    else:
        for key, value in values.items():
            setattr(grant, key, value)
        grant.version = (grant.version or 1) + 1
        grant.save()
    return grant


def revoke_grant(user, grant: ToolGrant, reason: str = "") -> ToolGrant:
    if grant.owner_id != user.id:
        raise AppError(code=error_codes.AGENT_GRANT_NOT_FOUND, message="工具授权不存在", status=404)
    with transaction.atomic():
        locked = ToolGrant.objects.select_for_update().select_related("tool_definition").get(pk=grant.pk)
        locked.enabled = False
        locked.revoked_at = timezone.now()
        locked.version = (locked.version or 1) + 1
        locked.save(update_fields=["enabled", "revoked_at", "version", "updated_at"])
        # Cancel pending approvals for this tool and fail waiting steps so a
        # revoked grant cannot be resumed by a stale approval.
        from .approvals import revoke_pending_for_tool

        revoke_pending_for_tool(user, locked.tool_definition.tool_name, reason or "工具授权已撤销")
    return locked


def build_idempotency_key(*, owner_id: int, tool: str, run_id: int, step_key: str, input_data: dict) -> str:
    import hashlib

    raw = f"{owner_id}:{run_id}:{step_key}:{tool}:{input_hash(input_data)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


__all__ = [
    "ensure_policy",
    "ensure_profile",
    "policy_snapshot",
    "default_budget",
    "merge_budget",
    "can_execute",
    "create_or_update_grant",
    "revoke_grant",
    "build_idempotency_key",
    "WORKSPACE_NAME_RE",
]
