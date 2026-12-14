from __future__ import annotations

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination
from apps.external_messages.models import ExternalMessage
from apps.tasks.models import Task
from apps.tasks.serializers import (
    TaskCreateSerializer,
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


def _invalid_state(message: str):
    raise AppError(code=error_codes.TASK_STATE_INVALID, message=message, status=409)


class TaskListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Task.objects.filter(user=request.user, deleted_at__isnull=True)
        status = request.query_params.get("status")
        priority = request.query_params.get("priority")
        source_message_id = request.query_params.get("source_message_id")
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

        task = Task.objects.create(
            user=request.user,
            title=data["title"],
            description=data.get("description", ""),
            priority=data.get("priority", Task.Priority.MEDIUM),
            due_at=data.get("due_at"),
            source_message_id=source_message_id,
            client_request_id=client_request_id,
            status=Task.Status.TODO,
            source=Task.Source.MANUAL,
            ai_generated=False,
        )
        return Response(TaskSerializer(task).data, status=201)


class TaskDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, task_id: int):
        return Response(TaskSerializer(_get_task(request.user, task_id)).data)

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

        for field, value in data.items():
            setattr(task, field, value)
        task.save()
        return Response(TaskSerializer(task).data)

    def delete(self, request, task_id: int):
        task = _get_task(request.user, task_id)
        task.deleted_at = timezone.now()
        task.save(update_fields=["deleted_at", "updated_at"])
        return Response(status=204)


class TaskConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, task_id: int):
        task = _get_task(request.user, task_id)
        if task.status != Task.Status.SUGGESTED:
            _invalid_state("只有 suggested 任务可以确认")
        task.status = Task.Status.TODO
        task.save(update_fields=["status", "updated_at"])
        return Response(TaskSerializer(task).data)


class TaskCompleteView(APIView):
    permission_classes = [IsAuthenticated]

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
