"""User decision services for AI insights and task candidates."""

from __future__ import annotations

from datetime import timezone as dt_timezone

from django.db import transaction
from django.utils import timezone

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.projects.models import Project
from apps.tasks.models import Task

from ..models import (
    AIInsight,
    AnalysisFeedback,
    EvidenceReference,
    TaskCandidate,
)


def _candidate_snapshot(candidate: TaskCandidate) -> dict:
    return {
        "title": candidate.title,
        "description": candidate.description,
        "priority": candidate.priority,
        "due_expression": candidate.due_expression,
        "normalized_due_at": (
            candidate.normalized_due_at.isoformat() if candidate.normalized_due_at else None
        ),
        "due_precision": candidate.due_precision,
        "assignee_type": candidate.assignee_type,
        "assignee_name": candidate.assignee_name,
        "project_id": candidate.project_id,
    }


def _task_snapshot(task: Task) -> dict:
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "priority": task.priority,
        "due_at": task.due_at.isoformat() if task.due_at else None,
        "due_expression": task.due_expression,
        "due_precision": task.due_precision,
        "assignee_type": task.assignee_type,
        "assignee_name": task.assignee_name,
        "project_id": task.project_id,
    }


def _resolve_project(user, project_id):
    if project_id is None:
        return None
    project = Project.objects.filter(
        user=user, id=project_id, deleted_at__isnull=True
    ).first()
    if project is None:
        raise AppError(
            code=error_codes.PROJECT_NOT_FOUND,
            message="项目不存在",
            status=404,
        )
    return project


def get_insight(user, insight_id: int) -> AIInsight:
    insight = (
        AIInsight.objects.select_related("project", "analysis_run")
        .filter(user=user, id=insight_id)
        .first()
    )
    if insight is None:
        raise AppError(
            code=error_codes.AI_INSIGHT_NOT_FOUND,
            message="AI 洞察不存在",
            status=404,
        )
    return insight


def get_task_candidate(user, candidate_id: int) -> TaskCandidate:
    candidate = (
        TaskCandidate.objects.select_related("project", "target_task", "accepted_task")
        .filter(user=user, id=candidate_id)
        .first()
    )
    if candidate is None:
        raise AppError(
            code=error_codes.TASK_CANDIDATE_NOT_FOUND,
            message="任务候选不存在",
            status=404,
        )
    return candidate


def confirm_insight(user, insight: AIInsight, *, note: str = "") -> AIInsight:
    if insight.user_id != user.id:
        raise AppError(code=error_codes.AI_INSIGHT_NOT_FOUND, message="AI 洞察不存在", status=404)
    if insight.status == AIInsight.Status.CONFIRMED:
        return insight
    if insight.status == AIInsight.Status.IGNORED:
        raise AppError(
            code=error_codes.CONFLICT,
            message="该洞察已被忽略，不能确认",
            status=409,
        )
    with transaction.atomic():
        before = {"status": insight.status}
        insight.status = AIInsight.Status.CONFIRMED
        insight.save(update_fields=["status", "updated_at"])
        created_project_id = None
        if insight.kind == AIInsight.Kind.PROJECT:
            existing = Project.objects.filter(
                user=user, name=insight.title[:200], deleted_at__isnull=True
            ).first()
            if existing is not None:
                insight.project = existing
                insight.project_status = AIInsight.ProjectStatus.CONFIRMED
            else:
                project = Project.objects.create(
                    user=user,
                    name=insight.title[:200],
                    description=insight.content,
                )
                insight.project = project
                insight.project_status = AIInsight.ProjectStatus.CONFIRMED
                created_project_id = project.id
            insight.save(
                update_fields=["project", "project_status", "updated_at"]
            )
        AnalysisFeedback.objects.create(
            user=user,
            insight=insight,
            action=AnalysisFeedback.Action.ACCEPT,
            before=before,
            after={"status": insight.status, "project_id": insight.project_id},
            note=note[:500],
            fingerprint=insight.fingerprint,
            semantic_key=insight.semantic_key,
        )
        if created_project_id:
            insight.payload = {**(insight.payload or {}), "created_project_id": created_project_id}
            insight.save(update_fields=["payload", "updated_at"])
    return insight


def ignore_insight(user, insight: AIInsight, *, note: str = "") -> AIInsight:
    if insight.user_id != user.id:
        raise AppError(code=error_codes.AI_INSIGHT_NOT_FOUND, message="AI 洞察不存在", status=404)
    if insight.status == AIInsight.Status.IGNORED:
        return insight
    if insight.status == AIInsight.Status.CONFIRMED:
        raise AppError(
            code=error_codes.CONFLICT,
            message="已确认的洞察不能忽略",
            status=409,
        )
    with transaction.atomic():
        insight.status = AIInsight.Status.IGNORED
        insight.save(update_fields=["status", "updated_at"])
        AnalysisFeedback.objects.create(
            user=user,
            insight=insight,
            action=AnalysisFeedback.Action.IGNORE,
            before={"status": "pending"},
            after={"status": "ignored"},
            note=note[:500],
            fingerprint=insight.fingerprint,
            semantic_key=insight.semantic_key,
        )
    return insight


_EDITABLE_FIELDS = {
    "title",
    "description",
    "priority",
    "due_at",
    "due_expression",
    "due_precision",
    "assignee_type",
    "assignee_name",
    "project_id",
}
_PRIORITIES = {"low", "medium", "high"}
_ASSIGNEE_TYPES = {"current_user", "other", "unassigned"}
_PRECISIONS = {"explicit_date", "relative", "vague", "unknown"}


def _validate_overrides(user, data: dict) -> dict:
    if not isinstance(data, dict):
        raise AppError(code=error_codes.VALIDATION_ERROR, message="请求体必须是对象", status=400)
    unknown = set(data) - _EDITABLE_FIELDS
    if unknown:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="包含不允许修改的字段",
            status=400,
        )
    cleaned: dict = {}
    if "title" in data:
        title = str(data["title"] or "").strip()
        if not title:
            raise AppError(code=error_codes.VALIDATION_ERROR, message="title 不能为空", status=400)
        cleaned["title"] = title[:200]
    if "description" in data:
        cleaned["description"] = str(data["description"] or "").strip()[:5000]
    if "priority" in data:
        priority = str(data["priority"]).lower()
        if priority not in _PRIORITIES:
            raise AppError(code=error_codes.VALIDATION_ERROR, message="priority 不合法", status=400)
        cleaned["priority"] = priority
    if "due_at" in data:
        value = data["due_at"]
        if value in (None, ""):
            cleaned["due_at"] = None
        else:
            from django.utils.dateparse import parse_datetime

            parsed = parse_datetime(str(value))
            if parsed is None:
                raise AppError(code=error_codes.VALIDATION_ERROR, message="due_at 不是合法时间", status=400)
            if timezone.is_naive(parsed):
                parsed = timezone.make_aware(parsed, dt_timezone.utc)
            cleaned["due_at"] = parsed
    if "due_expression" in data:
        cleaned["due_expression"] = str(data["due_expression"] or "").strip()[:200]
    if "due_precision" in data:
        precision = str(data["due_precision"]).lower()
        if precision not in _PRECISIONS:
            raise AppError(code=error_codes.VALIDATION_ERROR, message="due_precision 不合法", status=400)
        cleaned["due_precision"] = precision
    if "assignee_type" in data:
        assignee_type = str(data["assignee_type"]).lower()
        if assignee_type not in _ASSIGNEE_TYPES:
            raise AppError(code=error_codes.VALIDATION_ERROR, message="assignee_type 不合法", status=400)
        cleaned["assignee_type"] = assignee_type
    if "assignee_name" in data:
        value = data["assignee_name"]
        cleaned["assignee_name"] = str(value).strip()[:200] if value else None
    if "project_id" in data:
        project = _resolve_project(user, data["project_id"])
        cleaned["project"] = project
    return cleaned


def _apply_overrides_to_candidate(candidate: TaskCandidate, cleaned: dict) -> bool:
    changed = False
    for key, value in cleaned.items():
        if key == "due_at":
            if candidate.normalized_due_at != value:
                candidate.normalized_due_at = value
                changed = True
        elif key == "project":
            if candidate.project_id != (value.id if value else None):
                candidate.project = value
                candidate.project_status = (
                    TaskCandidate.ProjectStatus.CONFIRMED
                    if value is not None
                    else TaskCandidate.ProjectStatus.NONE
                )
                changed = True
        else:
            if getattr(candidate, key) != value:
                setattr(candidate, key, value)
                changed = True
    if candidate.assignee_type != TaskCandidate.AssigneeType.OTHER:
        if candidate.assignee_name is not None:
            candidate.assignee_name = None
            changed = True
    return changed


def edit_task_candidate(user, candidate: TaskCandidate, data: dict) -> TaskCandidate:
    if candidate.user_id != user.id:
        raise AppError(code=error_codes.TASK_CANDIDATE_NOT_FOUND, message="任务候选不存在", status=404)
    if candidate.status != TaskCandidate.Status.PENDING:
        raise AppError(
            code=error_codes.TASK_CANDIDATE_STATE_INVALID,
            message="只能修改待确认的任务候选",
            status=409,
        )
    cleaned = _validate_overrides(user, data)
    before = _candidate_snapshot(candidate)
    with transaction.atomic():
        _apply_overrides_to_candidate(candidate, cleaned)
        candidate.save()
        after = _candidate_snapshot(candidate)
        AnalysisFeedback.objects.create(
            user=user,
            task_candidate=candidate,
            action=AnalysisFeedback.Action.EDIT,
            before=before,
            after=after,
            fingerprint=candidate.fingerprint,
            semantic_key=candidate.semantic_key,
        )
    return candidate


def accept_task_candidate(user, candidate: TaskCandidate, data: dict | None = None) -> tuple[TaskCandidate, Task]:
    if candidate.user_id != user.id:
        raise AppError(code=error_codes.TASK_CANDIDATE_NOT_FOUND, message="任务候选不存在", status=404)
    if candidate.status in {TaskCandidate.Status.ACCEPTED, TaskCandidate.Status.EDITED}:
        task = candidate.accepted_task or candidate.target_task
        if task is None:
            raise AppError(
                code=error_codes.TASK_CANDIDATE_STATE_INVALID,
                message="候选已处理但关联任务不存在",
                status=409,
            )
        return candidate, task
    if candidate.status != TaskCandidate.Status.PENDING:
        raise AppError(
            code=error_codes.TASK_CANDIDATE_STATE_INVALID,
            message="该候选已被忽略或替换",
            status=409,
        )

    cleaned = _validate_overrides(user, data or {})
    before_candidate = _candidate_snapshot(candidate)
    with transaction.atomic():
        changed = _apply_overrides_to_candidate(candidate, cleaned)
        already_edited = AnalysisFeedback.objects.filter(
            task_candidate=candidate, action=AnalysisFeedback.Action.EDIT
        ).exists()
        changed = changed or already_edited
        project = candidate.project
        target = candidate.target_task
        target_before = _task_snapshot(target) if target is not None else {}
        primary_message_id = (
            EvidenceReference.objects.filter(task_candidate=candidate)
            .order_by("position", "id")
            .values_list("message_id", flat=True)
            .first()
        )
        action = candidate.action
        if action == TaskCandidate.Action.CREATE:
            if candidate.assignee_type == TaskCandidate.AssigneeType.OTHER and not candidate.assignee_name:
                raise AppError(
                    code=error_codes.VALIDATION_ERROR,
                    message="指派给他人时必须填写 assignee_name",
                    status=400,
                )
            task = Task.objects.create(
                user=user,
                title=candidate.title,
                description=candidate.description,
                status=Task.Status.TODO,
                priority=candidate.priority,
                due_at=candidate.normalized_due_at,
                due_expression=candidate.due_expression,
                due_precision=candidate.due_precision,
                assignee_type=candidate.assignee_type,
                assignee_name=candidate.assignee_name,
                project=project,
                source_message_id=primary_message_id,
                source=Task.Source.AI_EXTRACTION,
                ai_generated=True,
                confidence=candidate.confidence,
            )
        else:
            if target is None or target.user_id != user.id or target.deleted_at is not None:
                raise AppError(
                    code=error_codes.TASK_CANDIDATE_STATE_INVALID,
                    message="关联任务不存在，请刷新候选",
                    status=409,
                )
            task = target
            if action == TaskCandidate.Action.UPDATE:
                if task.status in {Task.Status.DONE, Task.Status.CANCELLED}:
                    raise AppError(
                        code=error_codes.TASK_STATE_INVALID,
                        message="关联任务已结束，不能更新",
                        status=409,
                    )
                task.title = candidate.title
                task.description = candidate.description
                task.priority = candidate.priority
                task.due_at = candidate.normalized_due_at
                task.due_expression = candidate.due_expression
                task.due_precision = candidate.due_precision
                task.assignee_type = candidate.assignee_type
                task.assignee_name = candidate.assignee_name
                task.project = project
                task.save()
            elif action == TaskCandidate.Action.COMPLETE:
                if task.status == Task.Status.DONE:
                    pass
                elif task.status in {Task.Status.TODO, Task.Status.DOING}:
                    task.status = Task.Status.DONE
                    task.completed_at = timezone.now()
                    task.save(update_fields=["status", "completed_at", "updated_at"])
                else:
                    raise AppError(
                        code=error_codes.TASK_STATE_INVALID,
                        message="当前任务状态不能完成",
                        status=409,
                    )
            elif action == TaskCandidate.Action.CANCEL:
                if task.status == Task.Status.CANCELLED:
                    pass
                elif task.status in {
                    Task.Status.SUGGESTED,
                    Task.Status.TODO,
                    Task.Status.DOING,
                }:
                    task.status = Task.Status.CANCELLED
                    task.save(update_fields=["status", "updated_at"])
                else:
                    raise AppError(
                        code=error_codes.TASK_STATE_INVALID,
                        message="当前任务状态不能取消",
                        status=409,
                    )

        now = timezone.now()
        candidate.accepted_task = task
        candidate.accepted_at = now
        candidate.status = (
            TaskCandidate.Status.EDITED if changed else TaskCandidate.Status.ACCEPTED
        )
        if project is not None and candidate.project_status == TaskCandidate.ProjectStatus.SUGGESTED:
            candidate.project_status = TaskCandidate.ProjectStatus.CONFIRMED
        candidate.save()
        AnalysisFeedback.objects.create(
            user=user,
            task_candidate=candidate,
            action=AnalysisFeedback.Action.EDIT if changed else AnalysisFeedback.Action.ACCEPT,
            before={"candidate": before_candidate, "task": target_before},
            after={"candidate": _candidate_snapshot(candidate), "task": _task_snapshot(task)},
            fingerprint=candidate.fingerprint,
            semantic_key=candidate.semantic_key,
        )
    return candidate, task


def ignore_task_candidate(
    user, candidate: TaskCandidate, *, note: str = ""
) -> TaskCandidate:
    if candidate.user_id != user.id:
        raise AppError(code=error_codes.TASK_CANDIDATE_NOT_FOUND, message="任务候选不存在", status=404)
    if candidate.status == TaskCandidate.Status.IGNORED:
        return candidate
    if candidate.status in {TaskCandidate.Status.ACCEPTED, TaskCandidate.Status.EDITED}:
        raise AppError(
            code=error_codes.TASK_CANDIDATE_STATE_INVALID,
            message="已采纳的候选不能忽略",
            status=409,
        )
    with transaction.atomic():
        candidate.status = TaskCandidate.Status.IGNORED
        candidate.ignored_at = timezone.now()
        candidate.save(update_fields=["status", "ignored_at", "updated_at"])
        AnalysisFeedback.objects.create(
            user=user,
            task_candidate=candidate,
            action=AnalysisFeedback.Action.IGNORE,
            before={"status": "pending"},
            after={"status": "ignored"},
            note=note[:500],
            fingerprint=candidate.fingerprint,
            semantic_key=candidate.semantic_key,
        )
    return candidate
