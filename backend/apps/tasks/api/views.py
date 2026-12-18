from __future__ import annotations

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination
from apps.external_messages.models import EvidenceReference, ExternalMessage
from apps.external_messages.serializers import EvidenceMessageSerializer
from apps.projects.models import Project
from apps.tasks.models import Task
from apps.tasks.serializers import (
    TaskCreateSerializer,
    TaskEvidenceResponseSerializer,
    TaskSerializer,
    TaskUpdateSerializer,
)

ORDERING_FIELDS = {
    "due_at",
    "-due_at",
    "created_at",
    "-created_at",
    "updated_at",
    "-updated_at",
}

ALLOWED_PATCH_TRANSITIONS = {
    (Task.Status.TODO, Task.Status.DOING),
    (Task.Status.DOING, Task.Status.TODO),
    (Task.Status.SUGGESTED, Task.Status.CANCELLED),
    (Task.Status.TODO, Task.Status.CANCELLED),
    (Task.Status.DOING, Task.Status.CANCELLED),
}


def _get_task(user, task_id):
    task = Task.objects.filter(user=user, id=task_id, deleted_at__isnull=True).first()
    if task is None:
        raise AppError(
            code=error_codes.TASK_NOT_FOUND,
            message="任务不存在",
            status=404,
        )
    return task


def _resolve_project_id(user, project_id):
    if project_id is None:
        return None
    if not Project.objects.filter(
        user=user, id=project_id, deleted_at__isnull=True
    ).exists():
        raise AppError(
            code=error_codes.PROJECT_NOT_FOUND,
            message="项目不存在",
            status=404,
        )
    return project_id


def _invalid_state(message: str):
    raise AppError(code=error_codes.TASK_STATE_INVALID, message=message, status=409)


class TaskListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: TaskSerializer(many=True)},
        operation_id="tasks_list",
    )
    def get(self, request):
        queryset = Task.objects.filter(user=request.user, deleted_at__isnull=True).select_related("project")
        status = request.query_params.get("status")
        priority = request.query_params.get("priority")
        source_message_id = request.query_params.get("source_message_id")
        project_id = request.query_params.get("project_id")
        search = request.query_params.get("search")
        due_before = request.query_params.get("due_before")
        due_after = request.query_params.get("due_after")
        ordering = request.query_params.get("ordering", "-updated_at")

        if status:
            queryset = queryset.filter(status=status)
        if priority:
            queryset = queryset.filter(priority=priority)
        if source_message_id:
            queryset = queryset.filter(source_message_id=source_message_id)
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(description__icontains=search)
            )
        if due_before:
            parsed = parse_datetime(due_before)
            if parsed is None:
                raise AppError(
                    code=error_codes.VALIDATION_ERROR,
                    message="due_before 不是合法时间",
                    status=400,
                )
            queryset = queryset.filter(due_at__lt=parsed)
        if due_after:
            parsed = parse_datetime(due_after)
            if parsed is None:
                raise AppError(
                    code=error_codes.VALIDATION_ERROR,
                    message="due_after 不是合法时间",
                    status=400,
                )
            queryset = queryset.filter(due_at__gte=parsed)

        if ordering in ORDERING_FIELDS:
            queryset = queryset.order_by(ordering, "-id")
        else:
            queryset = queryset.order_by("-updated_at", "-id")

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(TaskSerializer(page, many=True).data)

    @extend_schema(
        request=TaskCreateSerializer,
        responses={200: TaskSerializer, 201: TaskSerializer},
        operation_id="tasks_create",
    )
    def post(self, request):
        serializer = TaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        client_request_id = data.get("client_request_id")
        if client_request_id:
            existing = Task.objects.filter(
                user=request.user,
                client_request_id=client_request_id,
                deleted_at__isnull=True,
            ).first()
            if existing is not None:
                return Response(TaskSerializer(existing).data, status=200)

        source_message_id = data.get("source_message_id")
        if source_message_id:
            owns_message = ExternalMessage.objects.filter(
                user=request.user, id=source_message_id
            ).exists()
            if not owns_message:
                raise AppError(
                    code=error_codes.MESSAGE_NOT_FOUND,
                    message="来源消息不存在",
                    status=404,
                )

        project_id = _resolve_project_id(request.user, data.get("project_id"))

        task = Task.objects.create(
            user=request.user,
            title=data["title"],
            description=data.get("description", ""),
            priority=data.get("priority", Task.Priority.MEDIUM),
            due_at=data.get("due_at"),
            due_expression=data.get("due_expression", ""),
            due_precision=data.get("due_precision", "unknown"),
            assignee_type=data.get("assignee_type", "unassigned"),
            assignee_name=data.get("assignee_name") or None,
            project_id=project_id,
            source_message_id=source_message_id,
            client_request_id=client_request_id,
            status=Task.Status.TODO,
            source=Task.Source.MANUAL,
            ai_generated=False,
        )
        return Response(TaskSerializer(task).data, status=201)


class TaskDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: TaskSerializer},
        operation_id="tasks_detail",
    )
    def get(self, request, task_id: int):
        return Response(TaskSerializer(_get_task(request.user, task_id)).data)

    @extend_schema(
        request=TaskUpdateSerializer,
        responses={200: TaskSerializer},
        operation_id="tasks_update",
    )
    def patch(self, request, task_id: int):
        task = _get_task(request.user, task_id)
        serializer = TaskUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        target_status = data.pop("status", None)
        if target_status and target_status != task.status:
            if (task.status, target_status) not in ALLOWED_PATCH_TRANSITIONS:
                _invalid_state("当前任务状态不允许该转换")
            task.status = target_status

        if "project_id" in data:
            data["project_id"] = _resolve_project_id(request.user, data["project_id"])
        for field, value in data.items():
            setattr(task, field, value)
        task.save()
        return Response(TaskSerializer(task).data)

    @extend_schema(
        request=None,
        responses={204: None},
        operation_id="tasks_delete",
    )
    def delete(self, request, task_id: int):
        task = _get_task(request.user, task_id)
        task.deleted_at = timezone.now()
        task.save(update_fields=["deleted_at", "updated_at"])
        return Response(status=204)


class TaskConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: TaskSerializer},
        operation_id="tasks_confirm",
    )
    def post(self, request, task_id: int):
        task = _get_task(request.user, task_id)
        if task.status != Task.Status.SUGGESTED:
            _invalid_state("只有 suggested 任务可以确认")
        task.status = Task.Status.TODO
        task.save(update_fields=["status", "updated_at"])
        return Response(TaskSerializer(task).data)


class TaskCompleteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: TaskSerializer},
        operation_id="tasks_complete",
    )
    def post(self, request, task_id: int):
        task = _get_task(request.user, task_id)
        if task.status == Task.Status.DONE:
            return Response(TaskSerializer(task).data)
        if task.status not in {Task.Status.TODO, Task.Status.DOING}:
            _invalid_state("当前任务状态不能完成")
        task.status = Task.Status.DONE
        task.completed_at = timezone.now()
        task.save(update_fields=["status", "completed_at", "updated_at"])
        return Response(TaskSerializer(task).data)


class TaskEvidenceView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: TaskEvidenceResponseSerializer},
        operation_id="tasks_evidence",
    )
    def get(self, request, task_id: int):
        task = _get_task(request.user, task_id)
        messages = {}
        refs = (
            EvidenceReference.objects.filter(
                user=request.user,
                task_candidate__accepted_task_id=task.id,
            )
            .select_related("message__source")
            .order_by("position", "id")
        )
        for ref in refs:
            if ref.message.user_id == request.user.id:
                messages.setdefault(ref.message_id, ref.message)
        if task.source_message_id:
            source_message = ExternalMessage.objects.select_related("source").filter(
                user=request.user,
                id=task.source_message_id,
                deleted_at__isnull=True,
            ).first()
            if source_message is not None:
                messages.setdefault(source_message.id, source_message)
        return Response(
            {
                "task_id": task.id,
                "messages": EvidenceMessageSerializer(
                    list(messages.values()), many=True
                ).data,
            }
        )
