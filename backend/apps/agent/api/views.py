"""M8 Agent control-plane API views (auth + owner isolation)."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination
from apps.projects.models import Project

from .. import approvals as approval_service
from .. import runtime
from ..models import (
    AgentEvent,
    AgentPlan,
    AgentPolicy,
    AgentProfile,
    AgentRun,
    AgentTrigger,
    ApprovalRequest,
    ToolDefinition,
    ToolGrant,
)
from ..policies import (
    WORKSPACE_NAME_RE,
    create_or_update_grant,
    ensure_policy,
    ensure_profile,
    revoke_grant,
)
from ..serializers import (
    AgentEventSerializer,
    AgentOverviewSerializer,
    AgentPlanResponseSerializer,
    AgentPlanSerializer,
    AgentPlanVersionSerializer,
    AgentPolicySerializer,
    AgentPolicyUpdateSerializer,
    AgentRunActionSerializer,
    AgentRunCreateSerializer,
    AgentRunDetailSerializer,
    AgentRunSerializer,
    AgentStepSerializer,
    AgentTriggerCreateSerializer,
    AgentTriggerSerializer,
    AgentTriggerUpdateSerializer,
    ApprovalDecisionSerializer,
    ApprovalRejectSerializer,
    ApprovalSerializer,
    GrantRevokeSerializer,
    KillSwitchSerializer,
    ToolDefinitionSerializer,
    ToolExecutionSerializer,
    ToolGrantCreateSerializer,
    ToolGrantSerializer,
    ToolGrantUpdateSerializer,
)
from ..tools.registry import sync_tool_definitions


def _validate_project_ids(user, values) -> list[int]:
    result = []
    for raw in values or []:
        try:
            pid = int(raw)
        except (TypeError, ValueError):
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="allowed_projects 包含非法 ID",
                status=400,
            )
        if not Project.objects.filter(user=user, id=pid, deleted_at__isnull=True).exists():
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="allowed_projects 包含无权项目",
                status=400,
            )
        if pid not in result:
            result.append(pid)
    return result


def _validate_workspaces(values) -> list[str]:
    result = []
    for value in values or []:
        if not isinstance(value, str) or not WORKSPACE_NAME_RE.fullmatch(value):
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="allowed_workspaces 格式非法",
                status=400,
            )
        if value not in result:
            result.append(value)
    return result


class AgentOverviewView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: AgentOverviewSerializer}, operation_id="agent_overview")
    def get(self, request):
        policy = ensure_policy(request.user)
        qs = AgentRun.objects.filter(owner=request.user)
        recent = qs.order_by("-created_at", "-id")[:5]
        waiting = ApprovalRequest.objects.filter(
            owner=request.user, status=ApprovalRequest.Status.PENDING
        ).count()
        return Response(
            {
                "policy": AgentPolicySerializer(policy).data,
                "active_runs": qs.filter(status__in=runtime.ACTIVE_STATUSES).count(),
                "completed_runs": qs.filter(status=AgentRun.Status.COMPLETED).count(),
                "waiting_approvals": waiting,
                "recent_runs": AgentRunSerializer(recent, many=True).data,
            }
        )


class AgentRunListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: AgentRunSerializer(many=True)}, operation_id="agent_runs_list")
    def get(self, request):
        qs = AgentRun.objects.filter(owner=request.user).order_by("-created_at", "-id")
        status = request.query_params.get("status")
        if status:
            qs = qs.filter(status=status)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(AgentRunSerializer(page, many=True).data)

    @extend_schema(
        request=AgentRunCreateSerializer,
        responses={201: AgentRunDetailSerializer, 200: AgentRunDetailSerializer},
        operation_id="agent_runs_create",
    )
    def post(self, request):
        serializer = AgentRunCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        idem = request.headers.get("Idempotency-Key") or data.get("idempotency_key")
        run, created = runtime.create_run(
            request.user,
            goal=data["goal"],
            context_refs=data.get("context_refs") or [],
            autonomy_mode=data.get("autonomy_mode"),
            deadline=data.get("deadline"),
            budget=data.get("budget") or {},
            idempotency_key=idem,
        )
        return Response(
            AgentRunDetailSerializer(run).data, status=201 if created else 200
        )


class AgentRunDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: AgentRunDetailSerializer}, operation_id="agent_runs_detail")
    def get(self, request, run_id: int):
        run = runtime.get_run(request.user, run_id)
        return Response(AgentRunDetailSerializer(run).data)


class AgentRunActionView(APIView):
    permission_classes = [IsAuthenticated]
    action = ""

    @extend_schema(
        request=AgentRunActionSerializer,
        responses={200: AgentRunDetailSerializer},
        operation_id="agent_run_action_base",
    )
    def post(self, request, run_id: int):
        serializer = AgentRunActionSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.get("reason", "")
        if self.action == "cancel":
            run = runtime.cancel_run(request.user, run_id, reason=reason)
        elif self.action == "pause":
            run = runtime.pause_run(request.user, run_id)
        elif self.action == "resume":
            run = runtime.resume_run(request.user, run_id)
        elif self.action == "replan":
            run = runtime.request_manual_replan(request.user, run_id)
        else:
            raise AppError(code=error_codes.RESOURCE_NOT_FOUND, message="未知操作", status=404)
        return Response(AgentRunDetailSerializer(run).data)


class AgentRunPlanView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: AgentPlanResponseSerializer}, operation_id="agent_run_plan")
    def get(self, request, run_id: int):
        run = runtime.get_run(request.user, run_id)
        plans = AgentPlan.objects.filter(agent_run=run).order_by("version")
        version = request.query_params.get("version")
        if version:
            try:
                active = plans.filter(version=int(version)).first()
            except ValueError:
                active = None
        else:
            active = plans.filter(is_active=True).first() or plans.last()
        return Response(
            {
                "run_id": run.id,
                "active": AgentPlanSerializer(active).data if active else None,
                "versions": AgentPlanVersionSerializer(plans, many=True).data,
            }
        )


class AgentRunEventsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: AgentEventSerializer(many=True)}, operation_id="agent_run_events")
    def get(self, request, run_id: int):
        run = runtime.get_run(request.user, run_id)
        qs = AgentEvent.objects.filter(owner=request.user, agent_run=run).order_by("sequence", "id")
        after = request.query_params.get("after_sequence")
        if after:
            try:
                qs = qs.filter(sequence__gt=int(after))
            except ValueError:
                raise AppError(
                    code=error_codes.VALIDATION_ERROR,
                    message="after_sequence 非法",
                    status=400,
                )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(AgentEventSerializer(page, many=True).data)


class AgentRunExecutionsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ToolExecutionSerializer(many=True)},
        operation_id="agent_run_executions",
    )
    def get(self, request, run_id: int):
        run = runtime.get_run(request.user, run_id)
        qs = run.tool_executions.select_related("tool_definition").order_by("-created_at", "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(ToolExecutionSerializer(page, many=True).data)


class ApprovalListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ApprovalSerializer(many=True)}, operation_id="agent_approvals_list")
    def get(self, request):
        approval_service.expire_stale_approvals()
        qs = ApprovalRequest.objects.filter(owner=request.user).order_by("-created_at", "-id")
        status = request.query_params.get("status")
        run_id = request.query_params.get("run_id")
        if status:
            qs = qs.filter(status=status)
        if run_id:
            try:
                qs = qs.filter(agent_run_id=int(run_id))
            except ValueError:
                raise AppError(
                    code=error_codes.VALIDATION_ERROR, message="run_id 非法", status=400
                )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(ApprovalSerializer(page, many=True).data)


def _get_approval(user, approval_id: int) -> ApprovalRequest:
    approval = ApprovalRequest.objects.filter(owner=user, id=approval_id).first()
    if approval is None:
        raise AppError(
            code=error_codes.AGENT_APPROVAL_NOT_FOUND, message="审批请求不存在", status=404
        )
    return approval


class ApprovalDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ApprovalSerializer}, operation_id="agent_approval_detail")
    def get(self, request, approval_id: int):
        approval_service.expire_stale_approvals()
        return Response(ApprovalSerializer(_get_approval(request.user, approval_id)).data)


class ApprovalApproveView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ApprovalDecisionSerializer,
        responses={200: ApprovalSerializer},
        operation_id="agent_approval_approve",
    )
    def post(self, request, approval_id: int):
        serializer = ApprovalDecisionSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        approval = approval_service.approve_request(
            request.user, approval_id, note=serializer.validated_data.get("note", "")
        )
        return Response(ApprovalSerializer(approval).data)


class ApprovalRejectView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ApprovalRejectSerializer,
        responses={200: ApprovalSerializer},
        operation_id="agent_approval_reject",
    )
    def post(self, request, approval_id: int):
        serializer = ApprovalRejectSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        approval = approval_service.reject_request(
            request.user, approval_id, reason=serializer.validated_data.get("reason", "")
        )
        return Response(ApprovalSerializer(approval).data)


class ToolListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ToolDefinitionSerializer(many=True)}, operation_id="agent_tools_list")
    def get(self, request):
        sync_tool_definitions()
        tools = ToolDefinition.objects.all().order_by("category", "tool_name")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(tools, request)
        return paginator.get_paginated_response(ToolDefinitionSerializer(page, many=True).data)


class ToolDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ToolDefinitionSerializer}, operation_id="agent_tool_detail")
    def get(self, request, tool_id: int):
        sync_tool_definitions()
        tool = ToolDefinition.objects.filter(id=tool_id).first()
        if tool is None:
            raise AppError(code=error_codes.AGENT_TOOL_NOT_FOUND, message="工具不存在", status=404)
        return Response(ToolDefinitionSerializer(tool).data)


class ToolGrantListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ToolGrantSerializer(many=True)}, operation_id="agent_grants_list")
    def get(self, request):
        qs = ToolGrant.objects.filter(owner=request.user).select_related("tool_definition").order_by("id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(ToolGrantSerializer(page, many=True).data)

    @extend_schema(
        request=ToolGrantCreateSerializer,
        responses={201: ToolGrantSerializer},
        operation_id="agent_grants_create",
    )
    def post(self, request):
        serializer = ToolGrantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not data.get("tool_name") and not data.get("tool_definition_id"):
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="需要 tool_name 或 tool_definition_id",
                status=400,
            )
        sync_tool_definitions()
        from ..models import ToolDefinition, ToolGrant

        if data.get("tool_definition_id"):
            tool = ToolDefinition.objects.filter(id=data["tool_definition_id"]).first()
        else:
            tool = ToolDefinition.objects.filter(tool_name=data.get("tool_name")).first()
        if tool is not None and ToolGrant.objects.filter(
            owner=request.user, tool_definition=tool
        ).exists():
            raise AppError(
                code=error_codes.AGENT_GRANT_INVALID,
                message="该工具已有授权，请修改现有授权或先撤销",
                status=409,
            )
        grant = create_or_update_grant(request.user, data)
        return Response(
            ToolGrantSerializer(grant).data,
            status=201,
        )


def _get_grant(user, grant_id: int) -> ToolGrant:
    grant = ToolGrant.objects.filter(owner=user, id=grant_id).select_related("tool_definition").first()
    if grant is None:
        raise AppError(code=error_codes.AGENT_GRANT_NOT_FOUND, message="工具授权不存在", status=404)
    return grant


class ToolGrantDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ToolGrantSerializer}, operation_id="agent_grant_detail")
    def get(self, request, grant_id: int):
        return Response(ToolGrantSerializer(_get_grant(request.user, grant_id)).data)

    @extend_schema(
        request=ToolGrantUpdateSerializer,
        responses={200: ToolGrantSerializer},
        operation_id="agent_grant_update",
    )
    def patch(self, request, grant_id: int):
        grant = _get_grant(request.user, grant_id)
        serializer = ToolGrantUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if data.get("enabled") is True and grant.revoked_at is not None:
            # Re-enabling requires an explicit new grant creation semantics.
            raise AppError(
                code=error_codes.AGENT_GRANT_INVALID,
                message="已撤销授权请重新创建授权",
                status=409,
            )
        grant = create_or_update_grant(request.user, data, grant=grant)
        return Response(ToolGrantSerializer(grant).data)


class ToolGrantRevokeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=GrantRevokeSerializer,
        responses={200: ToolGrantSerializer},
        operation_id="agent_grant_revoke",
    )
    def post(self, request, grant_id: int):
        grant = _get_grant(request.user, grant_id)
        serializer = GrantRevokeSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        grant = revoke_grant(request.user, grant, reason=serializer.validated_data.get("reason", ""))
        return Response(ToolGrantSerializer(grant).data)


class AgentPolicyView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: AgentPolicySerializer}, operation_id="agent_policy_get")
    def get(self, request):
        policy = ensure_policy(request.user)
        return Response(AgentPolicySerializer(policy).data)

    @extend_schema(
        request=AgentPolicyUpdateSerializer,
        responses={200: AgentPolicySerializer},
        operation_id="agent_policy_update",
    )
    def patch(self, request):
        serializer = AgentPolicyUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        ensure_policy(request.user)
        profile = ensure_profile(request.user)
        with transaction.atomic():
            policy = AgentPolicy.objects.select_for_update().get(owner=request.user)
            if "allowed_projects" in data:
                data["allowed_projects"] = _validate_project_ids(
                    request.user, data["allowed_projects"]
                )
            if "allowed_workspaces" in data:
                data["allowed_workspaces"] = _validate_workspaces(data["allowed_workspaces"])
            profile_enabled = data.pop("profile_enabled", None)
            max_concurrent = data.pop("max_concurrent_runs", None)
            if profile_enabled is not None:
                profile.enabled = profile_enabled
            if max_concurrent is not None:
                profile.max_concurrent_runs = max_concurrent
            profile.save()
            for field, value in data.items():
                setattr(policy, field, value)
            policy.version += 1
            policy.save()
        return Response(AgentPolicySerializer(policy).data)


class AgentKillSwitchView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=KillSwitchSerializer,
        responses={200: AgentPolicySerializer},
        operation_id="agent_kill_switch",
    )
    def post(self, request):
        serializer = KillSwitchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = runtime.kill_switch(
            request.user,
            enabled=serializer.validated_data["enabled"],
            reason=serializer.validated_data.get("reason", ""),
        )
        return Response(AgentPolicySerializer(policy).data)


class AgentTriggerListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: AgentTriggerSerializer(many=True)}, operation_id="agent_triggers_list")
    def get(self, request):
        qs = AgentTrigger.objects.filter(owner=request.user).order_by("id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(AgentTriggerSerializer(page, many=True).data)

    @extend_schema(
        request=AgentTriggerCreateSerializer,
        responses={201: AgentTriggerSerializer},
        operation_id="agent_triggers_create",
    )
    def post(self, request):
        serializer = AgentTriggerCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        now = timezone.now()
        trigger = AgentTrigger.objects.create(
            owner=request.user,
            name=data["name"],
            goal=data["goal"],
            condition_type=data.get("condition_type", "schedule"),
            condition_json=data.get("condition_json") or {},
            interval_seconds=data.get("interval_seconds", 3600),
            enabled=data.get("enabled", False),
            next_run_at=now if data.get("enabled", False) else None,
        )
        return Response(AgentTriggerSerializer(trigger).data, status=201)


class AgentTriggerDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=AgentTriggerUpdateSerializer,
        responses={200: AgentTriggerSerializer},
        operation_id="agent_trigger_update",
    )
    def patch(self, request, trigger_id: int):
        trigger = AgentTrigger.objects.filter(owner=request.user, id=trigger_id).first()
        if trigger is None:
            raise AppError(
                code=error_codes.AGENT_TRIGGER_NOT_FOUND, message="触发器不存在", status=404
            )
        serializer = AgentTriggerUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(trigger, field, value)
        if trigger.enabled and trigger.next_run_at is None:
            trigger.next_run_at = timezone.now()
        trigger.save()
        return Response(AgentTriggerSerializer(trigger).data)
