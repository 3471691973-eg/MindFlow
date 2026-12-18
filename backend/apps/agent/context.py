"""Privileged-context builder for planner/runtime (user + conversation auth scoped)."""

from __future__ import annotations

import logging

from django.conf import settings
from django.db.models import Q

from apps.external_messages.m7.authorization import (
    is_ai_analysis_allowed,
    is_conversation_source,
)
from apps.external_messages.m7.retrieval import retrieve_evidence
from apps.projects.models import Project
from apps.tasks.models import Task

from .models import AgentPolicy, ToolDefinition

logger = logging.getLogger(__name__)


def _owned_project_ids(user, policy: AgentPolicy) -> list[int]:
    qs = Project.objects.filter(user=user, deleted_at__isnull=True)
    if policy.allowed_projects:
        try:
            ids = [int(x) for x in policy.allowed_projects]
        except (TypeError, ValueError):
            ids = []
        qs = qs.filter(id__in=ids)
    return list(qs.exclude(status=Project.Status.ARCHIVED).values_list("id", flat=True)[:30])


def _message_allowed(user, source_kind: str, conversation_id: str | None) -> bool:
    if not is_conversation_source(source_kind):
        return True
    return bool(is_ai_analysis_allowed(user, source_kind, conversation_id))


def build_context(
    user,
    goal: str,
    context_refs: list | None = None,
    *,
    policy: AgentPolicy,
) -> dict:
    refs = context_refs if isinstance(context_refs, list) else []
    allowed_projects = _owned_project_ids(user, policy)
    projects = list(
        Project.objects.filter(
            user=user, deleted_at__isnull=True, id__in=allowed_projects
        ).order_by("-updated_at", "-id")[:20]
    )
    project_data = [
        {
            "id": p.id,
            "name": p.name,
            "description": (p.description or "")[:500],
            "goals": (p.goals or "")[:500],
            "status": p.status,
            "keywords": list(p.keywords or [])[:10],
        }
        for p in projects
    ]

    tasks_qs = Task.objects.filter(
        user=user, deleted_at__isnull=True
    ).select_related("project")
    if policy.allowed_projects:
        tasks_qs = tasks_qs.filter(project_id__in=allowed_projects)
    tasks = list(tasks_qs.order_by("-updated_at", "-id")[:30])
    task_data = [
        {
            "id": t.id,
            "title": t.title,
            "description": (t.description or "")[:300],
            "status": t.status,
            "priority": t.priority,
            "project_id": t.project_id,
            "due_expression": t.due_expression,
        }
        for t in tasks
    ]

    skipped_refs = []
    explicit_project_ids: set[int] = set()
    explicit_task_ids: set[int] = set()
    explicit_conversations: set[str] = set()
    for ref in refs:
        if not isinstance(ref, dict):
            skipped_refs.append({"ref": ref, "reason": "invalid_ref"})
            continue
        rtype = ref.get("type")
        if rtype == "project":
            try:
                pid = int(ref.get("id"))
            except (TypeError, ValueError):
                skipped_refs.append({"ref": ref, "reason": "invalid_project_id"})
                continue
            if Project.objects.filter(user=user, id=pid, deleted_at__isnull=True).exists():
                explicit_project_ids.add(pid)
            else:
                skipped_refs.append({"ref": ref, "reason": "project_not_found"})
        elif rtype == "task":
            try:
                tid = int(ref.get("id"))
            except (TypeError, ValueError):
                skipped_refs.append({"ref": ref, "reason": "invalid_task_id"})
                continue
            if Task.objects.filter(user=user, id=tid, deleted_at__isnull=True).exists():
                explicit_task_ids.add(tid)
            else:
                skipped_refs.append({"ref": ref, "reason": "task_not_found"})
        elif rtype == "conversation":
            cid = str(ref.get("conversation_id") or "").strip()
            if cid and is_ai_analysis_allowed(user, ref.get("source") or "dingtalk", cid):
                explicit_conversations.add(cid)
            else:
                skipped_refs.append({"ref": ref, "reason": "conversation_not_authorized"})
        else:
            skipped_refs.append({"ref": ref, "reason": "unsupported_ref"})

    # Include explicitly referenced owned projects/tasks even if outside default window.
    if explicit_project_ids:
        extra_projects = Project.objects.filter(
            user=user, deleted_at__isnull=True, id__in=explicit_project_ids
        )
        existing_ids = {p["id"] for p in project_data}
        for p in extra_projects:
            if p.id not in existing_ids:
                project_data.append(
                    {
                        "id": p.id,
                        "name": p.name,
                        "description": (p.description or "")[:500],
                        "goals": (p.goals or "")[:500],
                        "status": p.status,
                        "keywords": list(p.keywords or [])[:10],
                    }
                )
    if explicit_task_ids:
        existing_task_ids = {t["id"] for t in task_data}
        for t in Task.objects.filter(
            user=user, deleted_at__isnull=True, id__in=explicit_task_ids
        ):
            if t.id not in existing_task_ids:
                task_data.append(
                    {
                        "id": t.id,
                        "title": t.title,
                        "description": (t.description or "")[:300],
                        "status": t.status,
                        "priority": t.priority,
                        "project_id": t.project_id,
                        "due_expression": t.due_expression,
                    }
                )

    query = " ".join(
        [goal or ""]
        + [" ".join(p["keywords"]) for p in project_data[:3]]
        + [p["name"] for p in project_data[:3]]
    )[:1000]
    evidence_messages: list[dict] = []
    try:
        retrieved = retrieve_evidence(user, query, include_memory=False)
        for msg in retrieved.messages:
            if _message_allowed(user, msg.get("source"), msg.get("conversation_id")):
                evidence_messages.append(
                    {
                        "id": msg.get("id"),
                        "source": msg.get("source"),
                        "conversation_id": msg.get("conversation_id"),
                        "conversation_title": msg.get("conversation_title"),
                        "sender_name": msg.get("sender_name"),
                        "content": msg.get("content"),
                        "sent_at": msg.get("sent_at"),
                    }
                )
    except Exception as exc:  # noqa: BLE001 - retrieval must not crash planning
        logger.warning("agent_context_evidence_failed: %s", exc.__class__.__name__)

    # Explicit authorized conversations: include recent matching messages only.
    if explicit_conversations:
        from apps.external_messages.models import ExternalMessage

        for cid in explicit_conversations:
            if any(m.get("conversation_id") == cid for m in evidence_messages):
                continue
            message = (
                ExternalMessage.objects.filter(
                    user=user,
                    conversation_id=cid,
                    deleted_at__isnull=True,
                    is_recalled=False,
                )
                .order_by("-sent_at", "-received_at", "-id")
                .first()
            )
            if message is not None and _message_allowed(user, message.source.kind, cid):
                evidence_messages.append(
                    {
                        "id": message.id,
                        "source": message.source.kind,
                        "conversation_id": cid,
                        "conversation_title": message.conversation_title,
                        "sender_name": message.sender_name,
                        "content": (message.content or "")[: settings.M7_ANALYSIS_MAX_MESSAGE_CHARS],
                        "sent_at": (message.sent_at or message.received_at).isoformat(),
                    }
                )

    memories_data = []
    try:
        from apps.memory.services.retrieval import retrieve as retrieve_memories

        for entry in retrieve_memories(user, goal, limit=settings.M7_RETRIEVAL_LIMIT):
            memories_data.append(
                {
                    "id": entry.id,
                    "category": entry.category,
                    "text": entry.text[:500],
                    "importance": entry.importance,
                }
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("agent_context_memory_failed: %s", exc.__class__.__name__)

    from django.utils import timezone
    from .models import ToolGrant

    now = timezone.now()
    granted_tool_ids = list(
        ToolGrant.objects.filter(
            owner=user,
            enabled=True,
            revoked_at__isnull=True,
            tool_definition__enabled=True,
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .values_list("tool_definition_id", flat=True)
    )
    tools = list(
        ToolDefinition.objects.filter(enabled=True, id__in=granted_tool_ids).order_by(
            "tool_name"
        )
    )
    tool_data = [
        {
            "tool_name": t.tool_name,
            "display_name": t.display_name,
            "description": t.description,
            "category": t.category,
            "risk_level": t.risk_level,
            "input_schema": t.input_schema,
            "requires_approval": t.requires_approval,
        }
        for t in tools
    ]
    context = {
        "goal": goal,
        "projects": project_data,
        "tasks": task_data,
        "evidence_messages": evidence_messages[:12],
        "memories": memories_data[:8],
        "tools": tool_data,
        "policy": {
            "autonomy_mode": policy.autonomy_mode,
            "default_risk_policy": policy.default_risk_policy,
            "max_risk_level": policy.max_risk_level,
            "allowed_projects": list(policy.allowed_projects or []),
            "allowed_workspaces": list(policy.allowed_workspaces or []),
        },
        "sources": {
            "project_ids": [p["id"] for p in project_data],
            "task_ids": [t["id"] for t in task_data],
            "message_ids": [m["id"] for m in evidence_messages[:12]],
            "memory_ids": [m["id"] for m in memories_data[:8]],
            "skipped_refs": skipped_refs,
        },
    }
    return context


__all__ = ["build_context"]
