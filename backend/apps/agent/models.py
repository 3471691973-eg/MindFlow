"""M8 agent control-plane models (run/plan/step/tool/approval/events/jobs)."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q


RISK_LEVELS = ("L0", "L1", "L2", "L3")
RISK_ORDER = {level: idx for idx, level in enumerate(RISK_LEVELS)}


class AgentProfile(models.Model):
    class AutonomyMode(models.TextChoices):
        ASSIST = "assist", "assist"
        SUPERVISED = "supervised", "supervised"
        AUTONOMOUS = "autonomous", "autonomous"

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="agent_profile",
    )
    name = models.CharField(max_length=120, default="默认 Agent")
    enabled = models.BooleanField(default=True)
    autonomy_mode = models.CharField(
        max_length=20, choices=AutonomyMode.choices, default=AutonomyMode.SUPERVISED
    )
    max_concurrent_runs = models.PositiveSmallIntegerField(default=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_profiles"


class AgentPolicy(models.Model):
    class RiskPolicy(models.TextChoices):
        APPROVE_ALL = "approve_all", "approve_all"
        AUTO_LOW = "auto_low", "auto_low"
        APPROVE_HIGH = "approve_high", "approve_high"
        DENY_HIGH = "deny_high", "deny_high"

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="agent_policy",
    )
    name = models.CharField(max_length=120, default="默认策略")
    enabled = models.BooleanField(default=True)
    autonomy_mode = models.CharField(
        max_length=20,
        choices=AgentProfile.AutonomyMode.choices,
        default=AgentProfile.AutonomyMode.SUPERVISED,
    )
    default_risk_policy = models.CharField(
        max_length=20, choices=RiskPolicy.choices, default=RiskPolicy.AUTO_LOW
    )
    max_risk_level = models.CharField(max_length=4, default="L2")
    max_tool_calls = models.PositiveSmallIntegerField(default=15)
    max_model_calls = models.PositiveSmallIntegerField(default=8)
    max_total_tokens = models.PositiveIntegerField(default=20000)
    max_execution_seconds = models.PositiveIntegerField(default=600)
    max_retries = models.PositiveSmallIntegerField(default=2)
    max_replans = models.PositiveSmallIntegerField(default=2)
    allowed_projects = models.JSONField(default=list, blank=True)
    allowed_workspaces = models.JSONField(default=list, blank=True)
    proactive_enabled = models.BooleanField(default=False)
    kill_switch = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_policies"
        constraints = [
            models.CheckConstraint(
                condition=Q(autonomy_mode__in=["assist", "supervised", "autonomous"]),
                name="ck_agent_policy_mode",
            ),
            models.CheckConstraint(
                condition=Q(max_risk_level__in=["L0", "L1", "L2", "L3"]),
                name="ck_agent_policy_risk",
            ),
            models.CheckConstraint(
                condition=Q(default_risk_policy__in=[
                    "approve_all", "auto_low", "approve_high", "deny_high"
                ]),
                name="ck_agent_policy_risk_policy",
            ),
        ]


class ToolDefinition(models.Model):
    tool_name = models.CharField(max_length=80, unique=True)
    display_name = models.CharField(max_length=120)
    description = models.TextField()
    category = models.CharField(max_length=40)
    input_schema = models.JSONField(default=dict)
    output_schema = models.JSONField(default=dict)
    risk_level = models.CharField(max_length=4, default="L0")
    enabled = models.BooleanField(default=True)
    timeout_seconds = models.PositiveSmallIntegerField(default=30)
    max_output_bytes = models.PositiveIntegerField(default=65536)
    idempotent = models.BooleanField(default=True)
    requires_approval = models.BooleanField(default=False)
    version = models.CharField(max_length=20, default="1")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_tool_definitions"
        constraints = [
            models.CheckConstraint(
                condition=Q(risk_level__in=["L0", "L1", "L2", "L3"]),
                name="ck_agent_tool_risk",
            )
        ]


class ToolGrant(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="agent_tool_grants",
    )
    tool_definition = models.ForeignKey(
        ToolDefinition, on_delete=models.CASCADE, related_name="grants"
    )
    enabled = models.BooleanField(default=True)
    allowed_projects = models.JSONField(default=list, blank=True)
    allowed_workspaces = models.JSONField(default=list, blank=True)
    allowed_operations = models.JSONField(default=list, blank=True)
    max_risk_level = models.CharField(max_length=4, default="L1")
    approval_mode = models.CharField(max_length=20, default="inherit")
    version = models.PositiveIntegerField(default=1)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_tool_grants"
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "tool_definition"], name="uq_agent_grant_owner_tool"
            ),
            models.CheckConstraint(
                condition=Q(max_risk_level__in=["L0", "L1", "L2", "L3"]),
                name="ck_agent_grant_risk",
            ),
            models.CheckConstraint(
                condition=Q(approval_mode__in=["inherit", "always", "auto"]),
                name="ck_agent_grant_approval",
            ),
        ]


class AgentRun(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "queued"
        PLANNING = "planning", "planning"
        READY = "ready", "ready"
        RUNNING = "running", "running"
        PAUSED = "paused", "paused"
        WAITING_APPROVAL = "waiting_approval", "waiting_approval"
        RETRYING = "retrying", "retrying"
        COMPLETED = "completed", "completed"
        FAILED = "failed", "failed"
        CANCELLED = "cancelled", "cancelled"
        EXPIRED = "expired", "expired"

    class AutonomyMode(models.TextChoices):
        ASSIST = "assist", "assist"
        SUPERVISED = "supervised", "supervised"
        AUTONOMOUS = "autonomous", "autonomous"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_runs"
    )
    profile = models.ForeignKey(
        AgentProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="runs"
    )
    goal = models.TextField()
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.QUEUED)
    autonomy_mode = models.CharField(
        max_length=20, choices=AutonomyMode.choices, default=AutonomyMode.SUPERVISED
    )
    trigger = models.CharField(max_length=30, default="manual")
    context_refs = models.JSONField(default=list, blank=True)
    policy_snapshot = models.JSONField(default=dict, blank=True)
    risk_level = models.CharField(max_length=4, blank=True, default="")
    plan_version = models.PositiveIntegerField(default=0)
    idempotency_key = models.CharField(max_length=80, null=True, blank=True)
    execution_budget = models.JSONField(default=dict, blank=True)
    budget_used = models.JSONField(default=dict, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)
    retry_count = models.PositiveSmallIntegerField(default=0)
    replan_count = models.PositiveSmallIntegerField(default=0)
    current_step = models.ForeignKey(
        "AgentStep", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    result = models.JSONField(default=dict, blank=True)
    error = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "agent_runs"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "idempotency_key"],
                condition=Q(idempotency_key__isnull=False),
                name="uq_agent_run_owner_idem",
            ),
            models.CheckConstraint(
                condition=Q(status__in=[
                    "queued", "planning", "ready", "running", "paused",
                    "waiting_approval", "retrying", "completed", "failed",
                    "cancelled", "expired",
                ]),
                name="ck_agent_run_status",
            ),
        ]
        indexes = [
            models.Index(fields=["owner", "status"], name="idx_agent_run_owner_status"),
            models.Index(fields=["owner", "created_at"], name="idx_agent_run_owner_created"),
        ]


class AgentPlan(models.Model):
    agent_run = models.ForeignKey(AgentRun, on_delete=models.CASCADE, related_name="plans")
    version = models.PositiveIntegerField()
    goal_summary = models.TextField()
    plan_json = models.JSONField(default=dict)
    assumptions = models.JSONField(default=list, blank=True)
    expected_outcome = models.TextField(blank=True, default="")
    risk_assessment = models.JSONField(default=dict, blank=True)
    created_by = models.CharField(max_length=30, default="planner")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "agent_plans"
        ordering = ["agent_run_id", "version"]
        constraints = [
            models.UniqueConstraint(
                fields=["agent_run", "version"], name="uq_agent_plan_run_version"
            )
        ]


class AgentStep(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        RUNNING = "running", "running"
        SUCCEEDED = "succeeded", "succeeded"
        FAILED = "failed", "failed"
        SKIPPED = "skipped", "skipped"
        WAITING_APPROVAL = "waiting_approval", "waiting_approval"
        CANCELLED = "cancelled", "cancelled"

    agent_run = models.ForeignKey(AgentRun, on_delete=models.CASCADE, related_name="steps")
    plan = models.ForeignKey(AgentPlan, on_delete=models.CASCADE, related_name="steps")
    step_key = models.CharField(max_length=80)
    sequence = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    step_type = models.CharField(max_length=20, default="tool")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    dependencies = models.JSONField(default=list, blank=True)
    tool_name = models.CharField(max_length=80, blank=True, default="")
    input_json = models.JSONField(default=dict, blank=True)
    output_json = models.JSONField(default=dict, blank=True)
    success_criteria = models.JSONField(default=list, blank=True)
    risk_level = models.CharField(max_length=4, blank=True, default="")
    retry_count = models.PositiveSmallIntegerField(default=0)
    max_retries = models.PositiveSmallIntegerField(default=2)
    timeout_seconds = models.PositiveSmallIntegerField(default=30)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    error = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_steps"
        ordering = ["plan_id", "sequence", "id"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "step_key"], name="uq_agent_step_plan_key"),
            models.CheckConstraint(
                condition=Q(status__in=[
                    "pending", "running", "succeeded", "failed", "skipped",
                    "waiting_approval", "cancelled",
                ]),
                name="ck_agent_step_status",
            ),
        ]
        indexes = [
            models.Index(fields=["agent_run", "status"], name="idx_agent_step_run_status"),
        ]


class ToolExecution(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        WAITING_APPROVAL = "waiting_approval", "waiting_approval"
        RUNNING = "running", "running"
        SUCCEEDED = "succeeded", "succeeded"
        FAILED = "failed", "failed"
        CANCELLED = "cancelled", "cancelled"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tool_executions"
    )
    agent_run = models.ForeignKey(AgentRun, on_delete=models.CASCADE, related_name="tool_executions")
    agent_step = models.ForeignKey(AgentStep, on_delete=models.CASCADE, related_name="executions")
    tool_definition = models.ForeignKey(
        ToolDefinition, on_delete=models.PROTECT, related_name="executions"
    )
    idempotency_key = models.CharField(max_length=120, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    input_redacted = models.JSONField(default=dict, blank=True)
    output_redacted = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=60, blank=True, default="")
    error_message = models.CharField(max_length=500, blank=True, default="")
    risk_level = models.CharField(max_length=4, blank=True, default="")
    approval_request = models.ForeignKey(
        "ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="executions"
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    worker_id = models.CharField(max_length=80, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_tool_executions"
        ordering = ["-created_at", "-id"]


class ApprovalRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        APPROVED = "approved", "approved"
        REJECTED = "rejected", "rejected"
        EXPIRED = "expired", "expired"
        CANCELLED = "cancelled", "cancelled"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_approvals"
    )
    agent_run = models.ForeignKey(AgentRun, on_delete=models.CASCADE, related_name="approvals")
    agent_step = models.ForeignKey(AgentStep, on_delete=models.CASCADE, related_name="approvals")
    tool_execution = models.ForeignKey(
        ToolExecution, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    tool_name = models.CharField(max_length=80)
    operation_summary = models.CharField(max_length=300)
    risk_level = models.CharField(max_length=4, default="L2")
    reason = models.CharField(max_length=500, blank=True, default="")
    input_preview = models.JSONField(default=dict, blank=True)
    input_json = models.JSONField(default=dict, blank=True)
    input_hash = models.CharField(max_length=64)
    policy_version = models.PositiveIntegerField(default=1)
    plan_version = models.PositiveIntegerField(default=0)
    grant = models.ForeignKey(
        ToolGrant, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    grant_version = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    rejection_reason = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_approvals"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["pending", "approved", "rejected", "expired", "cancelled"]),
                name="ck_agent_approval_status",
            )
        ]
        indexes = [
            models.Index(fields=["owner", "status"], name="idx_agent_approval_owner_st"),
        ]


class AgentEvent(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_events"
    )
    agent_run = models.ForeignKey(AgentRun, on_delete=models.CASCADE, related_name="events")
    event_type = models.CharField(max_length=60)
    step_id = models.BigIntegerField(null=True, blank=True)
    payload_redacted = models.JSONField(default=dict, blank=True)
    sequence = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "agent_events"
        ordering = ["agent_run_id", "sequence", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["agent_run", "sequence"], name="uq_agent_event_run_sequence"
            )
        ]


class AgentJob(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "queued"
        RUNNING = "running", "running"
        SUCCEEDED = "succeeded", "succeeded"
        FAILED = "failed", "failed"
        CANCELLED = "cancelled", "cancelled"

    job_type = models.CharField(max_length=40)
    agent_run = models.ForeignKey(
        AgentRun, null=True, blank=True, on_delete=models.CASCADE, related_name="jobs"
    )
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    available_at = models.DateTimeField()
    lease_owner = models.CharField(max_length=80, blank=True, default="")
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    last_error = models.CharField(max_length=500, blank=True, default="")
    idempotency_key = models.CharField(max_length=120, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_jobs"
        ordering = ["available_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["idempotency_key"],
                condition=Q(idempotency_key__isnull=False),
                name="uq_agent_job_idem",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["queued", "running", "succeeded", "failed", "cancelled"]),
                name="ck_agent_job_status",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "available_at"], name="idx_agent_job_status_avail"),
        ]


class AgentTrigger(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_triggers"
    )
    name = models.CharField(max_length=120)
    goal = models.TextField()
    condition_type = models.CharField(max_length=30, default="schedule")
    condition_json = models.JSONField(default=dict, blank=True)
    interval_seconds = models.PositiveIntegerField(default=3600)
    enabled = models.BooleanField(default=False)
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    next_run_at = models.DateTimeField(null=True, blank=True)
    last_run = models.ForeignKey(
        AgentRun, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_triggers"
        ordering = ["id"]
