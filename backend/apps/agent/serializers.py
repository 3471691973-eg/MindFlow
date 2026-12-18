"""Serializers for M8 agent control-plane APIs."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import (
    AgentEvent,
    AgentPlan,
    AgentPolicy,
    AgentProfile,
    AgentRun,
    AgentStep,
    AgentTrigger,
    ApprovalRequest,
    ToolDefinition,
    ToolExecution,
    ToolGrant,
)


class AgentProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentProfile
        fields = [
            "id",
            "name",
            "enabled",
            "autonomy_mode",
            "max_concurrent_runs",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AgentPolicySerializer(serializers.ModelSerializer):
    profile = serializers.SerializerMethodField()

    @extend_schema_field(AgentProfileSerializer(allow_null=True))
    def get_profile(self, obj):
        profile = AgentProfile.objects.filter(owner_id=obj.owner_id).first()
        if profile is None:
            return None
        return AgentProfileSerializer(profile).data

    class Meta:
        model = AgentPolicy
        fields = [
            "id",
            "name",
            "enabled",
            "autonomy_mode",
            "default_risk_policy",
            "max_risk_level",
            "max_tool_calls",
            "max_model_calls",
            "max_total_tokens",
            "max_execution_seconds",
            "max_retries",
            "max_replans",
            "allowed_projects",
            "allowed_workspaces",
            "proactive_enabled",
            "kill_switch",
            "version",
            "profile",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AgentPolicyUpdateSerializer(serializers.Serializer):
    enabled = serializers.BooleanField(required=False)
    autonomy_mode = serializers.ChoiceField(
        choices=["assist", "supervised", "autonomous"], required=False
    )
    default_risk_policy = serializers.ChoiceField(
        choices=["approve_all", "auto_low", "approve_high", "deny_high"], required=False
    )
    max_risk_level = serializers.ChoiceField(
        choices=["L0", "L1", "L2", "L3"], required=False
    )
    max_tool_calls = serializers.IntegerField(required=False, min_value=1, max_value=200)
    max_model_calls = serializers.IntegerField(required=False, min_value=1, max_value=100)
    max_total_tokens = serializers.IntegerField(required=False, min_value=100, max_value=2000000)
    max_execution_seconds = serializers.IntegerField(required=False, min_value=1, max_value=86400)
    max_retries = serializers.IntegerField(required=False, min_value=0, max_value=10)
    max_replans = serializers.IntegerField(required=False, min_value=0, max_value=10)
    allowed_projects = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False
    )
    allowed_workspaces = serializers.ListField(
        child=serializers.CharField(max_length=64), required=False
    )
    proactive_enabled = serializers.BooleanField(required=False)
    max_concurrent_runs = serializers.IntegerField(required=False, min_value=1, max_value=10)
    profile_enabled = serializers.BooleanField(required=False)


class KillSwitchSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300)


class ToolDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ToolDefinition
        fields = [
            "id",
            "tool_name",
            "display_name",
            "description",
            "category",
            "input_schema",
            "output_schema",
            "risk_level",
            "enabled",
            "timeout_seconds",
            "max_output_bytes",
            "idempotent",
            "requires_approval",
            "version",
        ]
        read_only_fields = fields


class ToolGrantSerializer(serializers.ModelSerializer):
    tool_name = serializers.CharField(source="tool_definition.tool_name", read_only=True)
    tool_display_name = serializers.CharField(source="tool_definition.display_name", read_only=True)
    tool_risk_level = serializers.CharField(source="tool_definition.risk_level", read_only=True)

    class Meta:
        model = ToolGrant
        fields = [
            "id",
            "tool_definition_id",
            "tool_name",
            "tool_display_name",
            "tool_risk_level",
            "enabled",
            "allowed_projects",
            "allowed_workspaces",
            "allowed_operations",
            "max_risk_level",
            "approval_mode",
            "version",
            "expires_at",
            "revoked_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ToolGrantCreateSerializer(serializers.Serializer):
    tool_name = serializers.CharField(required=False, max_length=80)
    tool_definition_id = serializers.IntegerField(required=False, min_value=1)
    enabled = serializers.BooleanField(required=False)
    allowed_projects = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False
    )
    allowed_workspaces = serializers.ListField(
        child=serializers.CharField(max_length=64), required=False
    )
    allowed_operations = serializers.ListField(
        child=serializers.CharField(max_length=80), required=False
    )
    max_risk_level = serializers.ChoiceField(choices=["L0", "L1", "L2", "L3"], required=False)
    approval_mode = serializers.ChoiceField(
        choices=["inherit", "always", "auto"], required=False
    )
    expires_at = serializers.DateTimeField(required=False, allow_null=True)


class ToolGrantUpdateSerializer(ToolGrantCreateSerializer):
    tool_name = None
    tool_definition_id = None


class GrantRevokeSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300)


class AgentBudgetSerializer(serializers.Serializer):
    max_tool_calls = serializers.IntegerField(required=False, min_value=1, max_value=200)
    max_model_calls = serializers.IntegerField(required=False, min_value=1, max_value=100)
    max_tokens = serializers.IntegerField(required=False, min_value=100, max_value=2000000)
    max_execution_seconds = serializers.IntegerField(required=False, min_value=1, max_value=86400)


class AgentContextRefSerializer(serializers.Serializer):
    type = serializers.CharField(max_length=30)
    id = serializers.IntegerField(required=False)
    conversation_id = serializers.CharField(required=False, max_length=255)
    source = serializers.CharField(required=False, max_length=30)


class AgentRunCreateSerializer(serializers.Serializer):
    goal = serializers.CharField(max_length=4000)
    context_refs = AgentContextRefSerializer(many=True, required=False)
    autonomy_mode = serializers.ChoiceField(
        choices=["assist", "supervised", "autonomous"], required=False
    )
    deadline = serializers.DateTimeField(required=False, allow_null=True)
    budget = AgentBudgetSerializer(required=False)
    idempotency_key = serializers.CharField(required=False, allow_blank=True, max_length=80)


class AgentStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentStep
        fields = [
            "id",
            "step_key",
            "sequence",
            "title",
            "description",
            "step_type",
            "status",
            "dependencies",
            "tool_name",
            "input_json",
            "output_json",
            "success_criteria",
            "risk_level",
            "retry_count",
            "max_retries",
            "timeout_seconds",
            "started_at",
            "completed_at",
            "error",
        ]
        read_only_fields = fields


class AgentPlanSerializer(serializers.ModelSerializer):
    steps = AgentStepSerializer(many=True, read_only=True)

    class Meta:
        model = AgentPlan
        fields = [
            "id",
            "version",
            "goal_summary",
            "plan_json",
            "assumptions",
            "expected_outcome",
            "risk_assessment",
            "created_by",
            "is_active",
            "created_at",
            "steps",
        ]
        read_only_fields = fields


class AgentPlanVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentPlan
        fields = [
            "id",
            "version",
            "goal_summary",
            "expected_outcome",
            "risk_assessment",
            "created_by",
            "is_active",
            "created_at",
        ]
        read_only_fields = fields


class AgentRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentRun
        fields = [
            "id",
            "goal",
            "status",
            "autonomy_mode",
            "trigger",
            "context_refs",
            "policy_snapshot",
            "risk_level",
            "plan_version",
            "execution_budget",
            "budget_used",
            "deadline",
            "retry_count",
            "replan_count",
            "current_step_id",
            "result",
            "error",
            "created_at",
            "started_at",
            "completed_at",
            "cancelled_at",
            "updated_at",
        ]
        read_only_fields = fields


class AgentRunDetailSerializer(serializers.ModelSerializer):
    active_plan = serializers.SerializerMethodField()
    steps = serializers.SerializerMethodField()

    @extend_schema_field(AgentPlanSerializer(allow_null=True))
    def get_active_plan(self, obj):
        plan = AgentPlan.objects.filter(agent_run=obj, is_active=True).first()
        return AgentPlanSerializer(plan).data if plan else None

    @extend_schema_field(AgentStepSerializer(many=True))
    def get_steps(self, obj):
        plan = AgentPlan.objects.filter(agent_run=obj, is_active=True).first()
        if plan is None:
            return []
        steps = AgentStep.objects.filter(agent_run=obj, plan=plan).order_by("sequence")
        return AgentStepSerializer(steps, many=True).data

    class Meta:
        model = AgentRun
        fields = AgentRunSerializer.Meta.fields + ["active_plan", "steps"]
        read_only_fields = fields


class AgentEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentEvent
        fields = [
            "id",
            "event_type",
            "step_id",
            "payload_redacted",
            "sequence",
            "created_at",
        ]
        read_only_fields = fields


class ApprovalSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApprovalRequest
        fields = [
            "id",
            "agent_run_id",
            "agent_step_id",
            "tool_execution_id",
            "tool_name",
            "operation_summary",
            "risk_level",
            "reason",
            "input_preview",
            "input_hash",
            "policy_version",
            "plan_version",
            "grant_id",
            "grant_version",
            "status",
            "expires_at",
            "decided_at",
            "rejection_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ApprovalDecisionSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, max_length=500)


class ApprovalRejectSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)


class AgentRunActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300)


class AgentPlanResponseSerializer(serializers.Serializer):
    run_id = serializers.IntegerField()
    active = AgentPlanSerializer(allow_null=True)
    versions = AgentPlanVersionSerializer(many=True)


class AgentOverviewSerializer(serializers.Serializer):
    policy = AgentPolicySerializer()
    active_runs = serializers.IntegerField()
    completed_runs = serializers.IntegerField()
    waiting_approvals = serializers.IntegerField()
    recent_runs = AgentRunSerializer(many=True)


class ToolExecutionSerializer(serializers.ModelSerializer):
    tool_name = serializers.CharField(source="tool_definition.tool_name", read_only=True)

    class Meta:
        model = ToolExecution
        fields = [
            "id",
            "agent_run_id",
            "agent_step_id",
            "tool_name",
            "idempotency_key",
            "status",
            "attempts",
            "input_redacted",
            "output_redacted",
            "error_code",
            "error_message",
            "risk_level",
            "approval_request_id",
            "started_at",
            "completed_at",
            "duration_ms",
            "worker_id",
            "created_at",
        ]
        read_only_fields = fields


class AgentTriggerSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentTrigger
        fields = [
            "id",
            "name",
            "goal",
            "condition_type",
            "condition_json",
            "interval_seconds",
            "enabled",
            "last_triggered_at",
            "next_run_at",
            "last_run_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AgentTriggerCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    goal = serializers.CharField(max_length=4000)
    condition_type = serializers.ChoiceField(
        choices=["schedule", "project_status_equals", "task_status_exists"], required=False
    )
    condition_json = serializers.DictField(required=False)
    interval_seconds = serializers.IntegerField(required=False, min_value=1, max_value=604800)
    enabled = serializers.BooleanField(required=False)


class AgentTriggerUpdateSerializer(AgentTriggerCreateSerializer):
    name = serializers.CharField(max_length=120, required=False)
    goal = serializers.CharField(max_length=4000, required=False)
