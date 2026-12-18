from django.urls import path
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from ..serializers import AgentRunActionSerializer, AgentRunDetailSerializer

from .views import (
    AgentKillSwitchView,
    AgentOverviewView,
    AgentPolicyView,
    AgentRunActionView,
    AgentRunDetailView,
    AgentRunEventsView,
    AgentRunExecutionsView,
    AgentRunListCreateView,
    AgentRunPlanView,
    AgentTriggerDetailView,
    AgentTriggerListCreateView,
    ApprovalApproveView,
    ApprovalDetailView,
    ApprovalListView,
    ApprovalRejectView,
    ToolDetailView,
    ToolGrantDetailView,
    ToolGrantListCreateView,
    ToolGrantRevokeView,
    ToolListView,
)


class AgentRunCancelView(AgentRunActionView):
    action = "cancel"

    @extend_schema(
        request=AgentRunActionSerializer,
        responses={200: AgentRunDetailSerializer},
        operation_id="agent_run_cancel",
    )
    def post(self, request, run_id: int):
        return super().post(request, run_id)


class AgentRunPauseView(AgentRunActionView):
    action = "pause"

    @extend_schema(
        request=AgentRunActionSerializer,
        responses={200: AgentRunDetailSerializer},
        operation_id="agent_run_pause",
    )
    def post(self, request, run_id: int):
        return super().post(request, run_id)


class AgentRunResumeView(AgentRunActionView):
    action = "resume"

    @extend_schema(
        request=AgentRunActionSerializer,
        responses={200: AgentRunDetailSerializer},
        operation_id="agent_run_resume",
    )
    def post(self, request, run_id: int):
        return super().post(request, run_id)


class AgentRunReplanView(AgentRunActionView):
    action = "replan"

    @extend_schema(
        request=AgentRunActionSerializer,
        responses={200: AgentRunDetailSerializer},
        operation_id="agent_run_replan",
    )
    def post(self, request, run_id: int):
        return super().post(request, run_id)


urlpatterns = [
    path("overview", AgentOverviewView.as_view(), name="agent-overview"),
    path("runs", AgentRunListCreateView.as_view(), name="agent-runs"),
    path("runs/<int:run_id>", AgentRunDetailView.as_view(), name="agent-run-detail"),
    path("runs/<int:run_id>/cancel", AgentRunCancelView.as_view(), name="agent-run-cancel"),
    path("runs/<int:run_id>/pause", AgentRunPauseView.as_view(), name="agent-run-pause"),
    path("runs/<int:run_id>/resume", AgentRunResumeView.as_view(), name="agent-run-resume"),
    path("runs/<int:run_id>/replan", AgentRunReplanView.as_view(), name="agent-run-replan"),
    path("runs/<int:run_id>/plan", AgentRunPlanView.as_view(), name="agent-run-plan"),
    path("runs/<int:run_id>/events", AgentRunEventsView.as_view(), name="agent-run-events"),
    path(
        "runs/<int:run_id>/executions",
        AgentRunExecutionsView.as_view(),
        name="agent-run-executions",
    ),
    path("approvals", ApprovalListView.as_view(), name="agent-approvals"),
    path("approvals/<int:approval_id>", ApprovalDetailView.as_view(), name="agent-approval-detail"),
    path(
        "approvals/<int:approval_id>/approve",
        ApprovalApproveView.as_view(),
        name="agent-approval-approve",
    ),
    path(
        "approvals/<int:approval_id>/reject",
        ApprovalRejectView.as_view(),
        name="agent-approval-reject",
    ),
    path("tools", ToolListView.as_view(), name="agent-tools"),
    path("tools/<int:tool_id>", ToolDetailView.as_view(), name="agent-tool-detail"),
    path("tool-grants", ToolGrantListCreateView.as_view(), name="agent-tool-grants"),
    path("tool-grants/<int:grant_id>", ToolGrantDetailView.as_view(), name="agent-tool-grant-detail"),
    path(
        "tool-grants/<int:grant_id>/revoke",
        ToolGrantRevokeView.as_view(),
        name="agent-tool-grant-revoke",
    ),
    path("policy", AgentPolicyView.as_view(), name="agent-policy"),
    path("kill-switch", AgentKillSwitchView.as_view(), name="agent-kill-switch"),
    path("triggers", AgentTriggerListCreateView.as_view(), name="agent-triggers"),
    path("triggers/<int:trigger_id>", AgentTriggerDetailView.as_view(), name="agent-trigger-detail"),
]
