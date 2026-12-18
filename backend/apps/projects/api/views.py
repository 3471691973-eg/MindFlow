from __future__ import annotations

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination

from ..models import Project
from ..serializers import ProjectSerializer


def _get_project(user, project_id: int) -> Project:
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


class ProjectListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ProjectSerializer(many=True)},
        operation_id="projects_list",
    )
    def get(self, request):
        queryset = Project.objects.filter(user=request.user, deleted_at__isnull=True)
        status = request.query_params.get("status")
        search = request.query_params.get("search")
        if status:
            queryset = queryset.filter(status=status)
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(description__icontains=search)
                | Q(goals__icontains=search)
            )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            ProjectSerializer(page, many=True).data
        )

    @extend_schema(
        request=ProjectSerializer,
        responses={201: ProjectSerializer},
        operation_id="projects_create",
    )
    def post(self, request):
        serializer = ProjectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        if Project.objects.filter(
            user=request.user, name=name, deleted_at__isnull=True
        ).exists():
            raise AppError(
                code=error_codes.CONFLICT,
                message="已存在同名项目",
                status=409,
            )
        project = serializer.save(user=request.user)
        return Response(ProjectSerializer(project).data, status=201)


class ProjectDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ProjectSerializer},
        operation_id="projects_detail",
    )
    def get(self, request, project_id: int):
        return Response(ProjectSerializer(_get_project(request.user, project_id)).data)

    @extend_schema(
        request=ProjectSerializer,
        responses={200: ProjectSerializer},
        operation_id="projects_update",
    )
    def patch(self, request, project_id: int):
        project = _get_project(request.user, project_id)
        serializer = ProjectSerializer(project, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data.get("name")
        if name and name != project.name:
            if Project.objects.filter(
                user=request.user, name=name, deleted_at__isnull=True
            ).exclude(pk=project.pk).exists():
                raise AppError(
                    code=error_codes.CONFLICT,
                    message="已存在同名项目",
                    status=409,
                )
        project = serializer.save()
        return Response(ProjectSerializer(project).data)

    @extend_schema(
        request=None,
        responses={204: None},
        operation_id="projects_delete",
    )
    def delete(self, request, project_id: int):
        project = _get_project(request.user, project_id)
        project.deleted_at = timezone.now()
        project.save(update_fields=["deleted_at", "updated_at"])
        return Response(status=204)
