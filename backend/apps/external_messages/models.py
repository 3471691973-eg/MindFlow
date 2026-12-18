"""External message domain models.

The authoritative message store for Android/DWS/notification ingestion.
See docs/database/DATABASE.md §5.3–5.5.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class MessageSource(models.Model):
    class Kind(models.TextChoices):
        ANDROID_NOTIFICATION = "android_notification", "android_notification"
        ANDROID_SHARE = "android_share", "android_share"
        DINGTALK = "dingtalk", "dingtalk"
        FEISHU = "feishu", "feishu"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_sources",
    )
    kind = models.CharField(max_length=30, choices=Kind.choices)
    name = models.CharField(max_length=100)
    is_enabled = models.BooleanField(default=True)
    config = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "message_sources"
        ordering = ["kind", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "kind", "name"],
                condition=Q(deleted_at__isnull=True),
                name="uq_message_sources_user_kind_name",
            ),
        ]
        indexes = [models.Index(fields=["user", "is_enabled"], name="idx_msg_src_user_enabled")]

    def __str__(self) -> str:
        return f"{self.kind}:{self.name}"


class ExternalMessage(models.Model):
    class ContentType(models.TextChoices):
        TEXT = "text", "text"
        IMAGE = "image", "image"
        FILE = "file", "file"
        LINK = "link", "link"
        RICH = "rich", "rich"
        UNSUPPORTED = "unsupported", "unsupported"

    class ConversationType(models.TextChoices):
        GROUP = "group", "group"
        DIRECT = "direct", "direct"
        UNKNOWN = "unknown", "unknown"

    class AIStatus(models.TextChoices):
        PENDING = "pending", "pending"
        PROCESSING = "processing", "processing"
        PROCESSED = "processed", "processed"
        FAILED = "failed", "failed"
        SKIPPED = "skipped", "skipped"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="external_messages",
    )
    source = models.ForeignKey(
        MessageSource,
        on_delete=models.RESTRICT,
        related_name="messages",
    )
    external_id = models.CharField(max_length=255, null=True, blank=True)
    client_message_id = models.UUIDField(null=True, blank=True, default=uuid.uuid4)
    app_package = models.CharField(max_length=255, null=True, blank=True)
    app_name = models.CharField(max_length=100, null=True, blank=True)
    sender_id = models.CharField(max_length=255, null=True, blank=True)
    sender_name = models.CharField(max_length=200, null=True, blank=True)
    conversation_id = models.CharField(max_length=255, null=True, blank=True)
    conversation_type = models.CharField(
        max_length=20,
        choices=ConversationType.choices,
        default=ConversationType.UNKNOWN,
    )
    conversation_title = models.CharField(max_length=255, null=True, blank=True)
    content = models.TextField()
    content_type = models.CharField(
        max_length=20,
        choices=ContentType.choices,
        default=ContentType.TEXT,
    )
    received_at = models.DateTimeField()
    sent_at = models.DateTimeField(null=True, blank=True)
    is_edited = models.BooleanField(default=False)
    edited_at = models.DateTimeField(null=True, blank=True)
    is_recalled = models.BooleanField(default=False)
    recalled_at = models.DateTimeField(null=True, blank=True)
    dedup_hash = models.CharField(max_length=64)
    metadata = models.JSONField(default=dict, blank=True)
    attachments = models.JSONField(default=list, blank=True)
    ai_status = models.CharField(
        max_length=20,
        choices=AIStatus.choices,
        default=AIStatus.PENDING,
    )
    ai_processed_at = models.DateTimeField(null=True, blank=True)
    filter_reason = models.CharField(max_length=50, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "external_messages"
        ordering = ["-received_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "external_id"],
                condition=Q(external_id__isnull=False, deleted_at__isnull=True),
                name="uq_external_messages_source_external",
            ),
            models.UniqueConstraint(
                fields=["user", "client_message_id"],
                condition=Q(client_message_id__isnull=False),
                name="uq_external_messages_user_client",
            ),
            models.CheckConstraint(
                condition=Q(content_type__in=["text", "image", "file", "link", "rich", "unsupported"]),
                name="ck_external_messages_content_type",
            ),
            models.CheckConstraint(
                condition=Q(conversation_type__in=["group", "direct", "unknown"]),
                name="ck_external_messages_conversation_type",
            ),
            models.CheckConstraint(
                condition=Q(ai_status__in=["pending", "processing", "processed", "failed", "skipped"]),
                name="ck_external_messages_ai_status",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "received_at"], name="idx_ext_msg_user_received"),
            models.Index(fields=["user", "ai_status", "received_at"], name="idx_ext_msg_user_ai"),
            models.Index(fields=["user", "dedup_hash"], name="idx_ext_msg_user_dedup"),
            models.Index(fields=["source", "received_at"], name="idx_ext_msg_source_received"),
            models.Index(fields=["user", "is_recalled"], name="idx_ext_msg_user_recalled"),
            models.Index(
                fields=["user", "source", "conversation_id", "sent_at"],
                name="idx_ext_msg_conv_sent",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.source_id}:{self.external_id or self.id}"


class MessageSyncRecord(models.Model):
    """Client-reported history/realtime sync state.

    This is intentionally not a source of truth for messages; it records the
    last sync attempt so Android and the UI can display progress/errors.
    """

    class Mode(models.TextChoices):
        HISTORY = "history", "history"
        REALTIME = "realtime", "realtime"

    class Status(models.TextChoices):
        QUEUED = "queued", "queued"
        RUNNING = "running", "running"
        SUCCEEDED = "succeeded", "succeeded"
        PARTIAL = "partial", "partial"
        FAILED = "failed", "failed"
        CANCELLED = "cancelled", "cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_sync_records",
    )
    source = models.ForeignKey(
        MessageSource,
        on_delete=models.CASCADE,
        related_name="sync_records",
    )
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.HISTORY)
    conversation_id = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    cursor = models.JSONField(default=dict, blank=True)
    items_fetched = models.PositiveIntegerField(default=0)
    items_created = models.PositiveIntegerField(default=0)
    duplicates = models.PositiveIntegerField(default=0)
    failures = models.PositiveIntegerField(default=0)
    complete = models.BooleanField(default=False)
    error_code = models.CharField(max_length=50, null=True, blank=True)
    error_message = models.CharField(max_length=500, null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "message_sync_records"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="idx_msg_sync_user_created"),
            models.Index(fields=["user", "status"], name="idx_msg_sync_user_status"),
        ]

    def __str__(self) -> str:
        return f"sync:{self.id}:{self.status}"


class MessageInsight(models.Model):
    """AI-extracted candidate derived from one external message.

    Insights are candidates only: user confirmation promotes them to tasks or
    memory entries. The fingerprint makes re-analysis idempotent.
    """

    class Kind(models.TextChoices):
        TASK = "task", "task"
        IMPORTANT = "important", "important"
        MEMORY = "memory", "memory"
        PROJECT = "project", "project"

    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        CONFIRMED = "confirmed", "confirmed"
        IGNORED = "ignored", "ignored"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_insights",
    )
    message = models.ForeignKey(
        ExternalMessage,
        on_delete=models.CASCADE,
        related_name="insights",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    title = models.CharField(max_length=200)
    content = models.TextField(blank=True, default="")
    reason = models.CharField(max_length=300, blank=True, default="")
    confidence = models.FloatField(default=0.0)
    payload = models.JSONField(default=dict, blank=True)
    fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "message_insights"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["message", "kind", "fingerprint"],
                name="uq_message_insights_message_kind_fingerprint",
            ),
            models.CheckConstraint(
                condition=Q(kind__in=["task", "important", "memory", "project"]),
                name="ck_message_insights_kind",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["pending", "confirmed", "ignored"]),
                name="ck_message_insights_status",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status", "created_at"], name="idx_insight_user_status"),
        ]

    def __str__(self) -> str:
        return f"{self.kind}:{self.title[:40]}"


class ConversationContext(models.Model):
    """Per-user, per-source, per-conversation incremental analysis state."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversation_contexts",
    )
    source = models.ForeignKey(
        MessageSource,
        on_delete=models.CASCADE,
        related_name="conversation_contexts",
    )
    conversation_id = models.CharField(max_length=255)
    conversation_title = models.CharField(max_length=255, blank=True, default="")
    conversation_type = models.CharField(
        max_length=20,
        choices=ExternalMessage.ConversationType.choices,
        default=ExternalMessage.ConversationType.UNKNOWN,
    )
    analysis_enabled = models.BooleanField(default=True)
    context_version = models.PositiveIntegerField(default=0)
    pending_analysis = models.BooleanField(default=False)
    pending_message_count = models.PositiveIntegerField(default=0)
    last_analyzed_message_id = models.BigIntegerField(null=True, blank=True)
    last_analyzed_at = models.DateTimeField(null=True, blank=True)
    last_message_at = models.DateTimeField(null=True, blank=True)
    summary = models.TextField(blank=True, default="")
    summary_evidence_ids = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "conversation_contexts"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "source", "conversation_id"],
                name="uq_conv_context_user_source_conv",
            ),
            models.CheckConstraint(
                condition=Q(conversation_type__in=["group", "direct", "unknown"]),
                name="ck_conv_context_type",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "analysis_enabled"], name="idx_conv_ctx_user_enabled"
            ),
            models.Index(fields=["user", "updated_at"], name="idx_conv_ctx_user_updated"),
        ]

    def __str__(self) -> str:
        return f"ctx:{self.user_id}:{self.conversation_id}"


class AnalysisRun(models.Model):
    """Durable, retryable AI analysis job for one conversation window."""

    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        PROCESSING = "processing", "processing"
        SUCCEEDED = "succeeded", "succeeded"
        RETRY_WAITING = "retry_waiting", "retry_waiting"
        FAILED = "failed", "failed"

    class Trigger(models.TextChoices):
        INGEST = "ingest", "ingest"
        MANUAL = "manual", "manual"
        RETRY = "retry", "retry"
        SCHEDULED = "scheduled", "scheduled"
        MESSAGE_UPDATE = "message_update", "message_update"

    ACTIVE_STATUSES = (Status.PENDING, Status.PROCESSING, Status.RETRY_WAITING)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="analysis_runs",
    )
    source = models.ForeignKey(
        MessageSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="analysis_runs",
    )
    context = models.ForeignKey(
        ConversationContext,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="analysis_runs",
    )
    conversation_id = models.CharField(max_length=255)
    trigger = models.CharField(
        max_length=20, choices=Trigger.choices, default=Trigger.INGEST
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    idempotency_key = models.CharField(max_length=128, unique=True)
    force = models.BooleanField(default=False)
    input_message_ids = models.JSONField(default=list, blank=True)
    from_message_id = models.BigIntegerField(null=True, blank=True)
    to_message_id = models.BigIntegerField(null=True, blank=True)
    message_count = models.PositiveIntegerField(default=0)
    context_version = models.PositiveIntegerField(default=0)
    model = models.CharField(max_length=100, blank=True, default="")
    prompt_name = models.CharField(max_length=80, blank=True, default="")
    prompt_version = models.CharField(max_length=80, blank=True, default="")
    prompt_tokens = models.IntegerField(null=True, blank=True)
    completion_tokens = models.IntegerField(null=True, blank=True)
    total_tokens = models.IntegerField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    error_code = models.CharField(max_length=50, blank=True, default="")
    error_message = models.CharField(max_length=500, blank=True, default="")
    result_summary = models.JSONField(default=dict, blank=True)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "analysis_runs"
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "source", "conversation_id"],
                condition=Q(status__in=["pending", "processing", "retry_waiting"]),
                name="uq_analysis_runs_active_conversation",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "pending",
                        "processing",
                        "succeeded",
                        "retry_waiting",
                        "failed",
                    ]
                ),
                name="ck_analysis_runs_status",
            ),
            models.CheckConstraint(
                condition=Q(
                    trigger__in=["ingest", "manual", "retry", "scheduled", "message_update"]
                ),
                name="ck_analysis_runs_trigger",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status", "created_at"], name="idx_run_user_status"),
            models.Index(fields=["status", "scheduled_at"], name="idx_run_status_scheduled"),
            models.Index(fields=["user", "conversation_id"], name="idx_run_user_conv"),
        ]

    def __str__(self) -> str:
        return f"run:{self.id}:{self.status}"


class AIInsight(models.Model):
    """Context-level structured insight (event/risk/decision/progress/...)."""

    class Kind(models.TextChoices):
        SUMMARY = "summary", "summary"
        EVENT = "event", "event"
        DEADLINE = "deadline", "deadline"
        NOTIFICATION = "notification", "notification"
        DECISION = "decision", "decision"
        PROGRESS = "progress", "progress"
        RISK = "risk", "risk"
        PROBLEM = "problem", "problem"
        REQUIREMENT = "requirement", "requirement"
        DISCUSSION = "discussion", "discussion"
        COMMITMENT = "commitment", "commitment"
        CANCELLATION = "cancellation", "cancellation"
        UPDATE = "update", "update"
        CONFLICT = "conflict", "conflict"
        PROJECT = "project", "project"
        MEMORY = "memory", "memory"

    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        CONFIRMED = "confirmed", "confirmed"
        IGNORED = "ignored", "ignored"
        SUPERSEDED = "superseded", "superseded"

    class ProjectStatus(models.TextChoices):
        NONE = "none", "none"
        SUGGESTED = "suggested", "suggested"
        CONFIRMED = "confirmed", "confirmed"
        REJECTED = "rejected", "rejected"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_insights",
    )
    analysis_run = models.ForeignKey(
        AnalysisRun,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="insights",
    )
    context = models.ForeignKey(
        ConversationContext,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="insights",
    )
    conversation_id = models.CharField(max_length=255, blank=True, default="")
    kind = models.CharField(max_length=30, choices=Kind.choices)
    title = models.CharField(max_length=200)
    content = models.TextField(blank=True, default="")
    reason = models.CharField(max_length=300, blank=True, default="")
    severity = models.CharField(max_length=20, blank=True, default="")
    time_expression = models.CharField(max_length=200, blank=True, default="")
    normalized_at = models.DateTimeField(null=True, blank=True)
    time_precision = models.CharField(max_length=20, blank=True, default="unknown")
    confidence = models.FloatField(default=0.0)
    model_confidence = models.FloatField(default=0.0)
    evidence_count = models.PositiveSmallIntegerField(default=0)
    requires_confirmation = models.BooleanField(default=True)
    project = models.ForeignKey(
        "projects.Project",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ai_insights",
    )
    project_confidence = models.FloatField(default=0.0)
    project_status = models.CharField(
        max_length=20, choices=ProjectStatus.choices, default=ProjectStatus.NONE
    )
    payload = models.JSONField(default=dict, blank=True)
    fingerprint = models.CharField(max_length=64)
    semantic_key = models.CharField(max_length=64, db_index=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ai_insights"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "fingerprint"],
                name="uq_ai_insight_user_fingerprint",
            ),
            models.CheckConstraint(
                condition=Q(
                    kind__in=[
                        "summary",
                        "event",
                        "deadline",
                        "notification",
                        "decision",
                        "progress",
                        "risk",
                        "problem",
                        "requirement",
                        "discussion",
                        "commitment",
                        "cancellation",
                        "update",
                        "conflict",
                        "project",
                        "memory",
                    ]
                ),
                name="ck_ai_insight_kind",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["pending", "confirmed", "ignored", "superseded"]),
                name="ck_ai_insight_status",
            ),
            models.CheckConstraint(
                condition=Q(project_status__in=["none", "suggested", "confirmed", "rejected"]),
                name="ck_ai_insight_project_status",
            ),
            models.CheckConstraint(
                condition=Q(confidence__gte=0, confidence__lte=1),
                name="ck_ai_insight_confidence",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "kind", "status", "created_at"],
                name="idx_ai_insight_user_kind",
            ),
            models.Index(fields=["user", "project"], name="idx_ai_insight_user_project"),
            models.Index(
                fields=["user", "conversation_id", "created_at"],
                name="idx_ai_insight_user_conv",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind}:{self.title[:40]}"


class TaskCandidate(models.Model):
    """Proposed task lifecycle action awaiting explicit user decision."""

    class Action(models.TextChoices):
        CREATE = "create", "create"
        UPDATE = "update", "update"
        COMPLETE = "complete", "complete"
        CANCEL = "cancel", "cancel"

    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        ACCEPTED = "accepted", "accepted"
        EDITED = "edited", "edited"
        IGNORED = "ignored", "ignored"
        SUPERSEDED = "superseded", "superseded"

    class AssigneeType(models.TextChoices):
        CURRENT_USER = "current_user", "current_user"
        OTHER = "other", "other"
        UNASSIGNED = "unassigned", "unassigned"

    class DuePrecision(models.TextChoices):
        EXPLICIT_DATE = "explicit_date", "explicit_date"
        RELATIVE = "relative", "relative"
        VAGUE = "vague", "vague"
        UNKNOWN = "unknown", "unknown"

    class Priority(models.TextChoices):
        LOW = "low", "low"
        MEDIUM = "medium", "medium"
        HIGH = "high", "high"

    class ProjectStatus(models.TextChoices):
        NONE = "none", "none"
        SUGGESTED = "suggested", "suggested"
        CONFIRMED = "confirmed", "confirmed"
        REJECTED = "rejected", "rejected"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="task_candidates",
    )
    analysis_run = models.ForeignKey(
        AnalysisRun,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="task_candidates",
    )
    insight = models.ForeignKey(
        AIInsight,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="task_candidates",
    )
    source = models.ForeignKey(
        MessageSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="task_candidates",
    )
    conversation_id = models.CharField(max_length=255, blank=True, default="")
    action = models.CharField(max_length=20, choices=Action.choices, default=Action.CREATE)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    reason = models.CharField(max_length=300, blank=True, default="")
    assignee_type = models.CharField(
        max_length=20, choices=AssigneeType.choices, default=AssigneeType.UNASSIGNED
    )
    assignee_name = models.CharField(max_length=200, null=True, blank=True)
    due_expression = models.CharField(max_length=200, blank=True, default="")
    normalized_due_at = models.DateTimeField(null=True, blank=True)
    due_precision = models.CharField(
        max_length=20, choices=DuePrecision.choices, default=DuePrecision.UNKNOWN
    )
    priority = models.CharField(
        max_length=20, choices=Priority.choices, default=Priority.MEDIUM
    )
    project = models.ForeignKey(
        "projects.Project",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="task_candidates",
    )
    project_confidence = models.FloatField(default=0.0)
    project_status = models.CharField(
        max_length=20, choices=ProjectStatus.choices, default=ProjectStatus.NONE
    )
    target_task = models.ForeignKey(
        "tasks.Task",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="task_candidates",
    )
    accepted_task = models.ForeignKey(
        "tasks.Task",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    confidence = models.FloatField(default=0.0)
    model_confidence = models.FloatField(default=0.0)
    evidence_count = models.PositiveSmallIntegerField(default=0)
    requires_confirmation = models.BooleanField(default=True)
    payload = models.JSONField(default=dict, blank=True)
    fingerprint = models.CharField(max_length=64)
    semantic_key = models.CharField(max_length=64, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    accepted_at = models.DateTimeField(null=True, blank=True)
    ignored_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "task_candidates"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "fingerprint"],
                name="uq_task_candidate_user_fingerprint",
            ),
            models.CheckConstraint(
                condition=Q(action__in=["create", "update", "complete", "cancel"]),
                name="ck_task_candidate_action",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=["pending", "accepted", "edited", "ignored", "superseded"]
                ),
                name="ck_task_candidate_status",
            ),
            models.CheckConstraint(
                condition=Q(assignee_type__in=["current_user", "other", "unassigned"]),
                name="ck_task_candidate_assignee_type",
            ),
            models.CheckConstraint(
                condition=Q(
                    due_precision__in=["explicit_date", "relative", "vague", "unknown"]
                ),
                name="ck_task_candidate_due_precision",
            ),
            models.CheckConstraint(
                condition=Q(priority__in=["low", "medium", "high"]),
                name="ck_task_candidate_priority",
            ),
            models.CheckConstraint(
                condition=Q(project_status__in=["none", "suggested", "confirmed", "rejected"]),
                name="ck_task_candidate_project_status",
            ),
            models.CheckConstraint(
                condition=Q(confidence__gte=0, confidence__lte=1),
                name="ck_task_candidate_confidence",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "status", "created_at"],
                name="idx_task_cand_user_status",
            ),
            models.Index(fields=["user", "project"], name="idx_task_cand_user_project"),
            models.Index(fields=["user", "conversation_id"], name="idx_task_cand_user_conv"),
        ]

    def __str__(self) -> str:
        return f"{self.action}:{self.title[:40]}"


class EvidenceReference(models.Model):
    """Link between an AI result and the original message(s) proving it."""

    class Role(models.TextChoices):
        PRIMARY = "primary", "primary"
        SUPPORTING = "supporting", "supporting"
        CONTEXT = "context", "context"

    class EvidenceType(models.TextChoices):
        MESSAGE = "message", "message"
        QUOTED = "quoted", "quoted"
        CONTEXT = "context", "context"
        REPLY = "reply", "reply"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="evidence_references",
    )
    insight = models.ForeignKey(
        AIInsight,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="evidence_refs",
    )
    task_candidate = models.ForeignKey(
        TaskCandidate,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="evidence_refs",
    )
    message = models.ForeignKey(
        ExternalMessage,
        on_delete=models.CASCADE,
        related_name="evidence_references",
    )
    evidence_role = models.CharField(
        max_length=20, choices=Role.choices, default=Role.PRIMARY
    )
    evidence_type = models.CharField(
        max_length=20, choices=EvidenceType.choices, default=EvidenceType.MESSAGE
    )
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "evidence_references"
        ordering = ["position", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(insight__isnull=False) | Q(task_candidate__isnull=False),
                name="ck_evidence_ref_target",
            ),
            models.CheckConstraint(
                condition=Q(evidence_role__in=["primary", "supporting", "context"]),
                name="ck_evidence_ref_role",
            ),
            models.CheckConstraint(
                condition=Q(evidence_type__in=["message", "quoted", "context", "reply"]),
                name="ck_evidence_ref_type",
            ),
            models.UniqueConstraint(
                fields=["insight", "message"],
                condition=Q(insight__isnull=False),
                name="uq_evidence_ref_insight_message",
            ),
            models.UniqueConstraint(
                fields=["task_candidate", "message"],
                condition=Q(task_candidate__isnull=False),
                name="uq_evidence_ref_candidate_message",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "message"], name="idx_evidence_user_message"),
            models.Index(fields=["insight"], name="idx_evidence_insight"),
            models.Index(fields=["task_candidate"], name="idx_evidence_candidate"),
        ]

    def __str__(self) -> str:
        return f"evidence:{self.message_id}"


class AnalysisFeedback(models.Model):
    """User decision history for insights and task candidates."""

    class Action(models.TextChoices):
        ACCEPT = "accept", "accept"
        EDIT = "edit", "edit"
        IGNORE = "ignore", "ignore"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="analysis_feedback",
    )
    insight = models.ForeignKey(
        AIInsight,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="feedback",
    )
    task_candidate = models.ForeignKey(
        TaskCandidate,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="feedback",
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")
    fingerprint = models.CharField(max_length=64, blank=True, default="")
    semantic_key = models.CharField(max_length=64, blank=True, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "analysis_feedback"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(action__in=["accept", "edit", "ignore"]),
                name="ck_analysis_feedback_action",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "created_at"], name="idx_feedback_user_created"),
            models.Index(fields=["user", "action"], name="idx_feedback_user_action"),
        ]

    def __str__(self) -> str:
        return f"feedback:{self.action}"


class ConversationAuthorization(models.Model):
    """User-level, per-conversation collection/upload/AI authorization.

    Authorization state is authoritative on the backend. Android keeps a local
    mirror for UI and pre-upload gating, but the server always re-validates
    upload and AI permissions before accepting messages or calling a model.
    """

    class Status(models.TextChoices):
        UNAUTHORIZED = "unauthorized", "unauthorized"
        AUTHORIZED = "authorized", "authorized"
        PAUSED = "paused", "paused"
        REVOKED = "revoked", "revoked"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversation_authorizations",
    )
    source = models.ForeignKey(
        MessageSource,
        on_delete=models.CASCADE,
        related_name="conversation_authorizations",
    )
    conversation_id = models.CharField(max_length=255)
    conversation_name = models.CharField(max_length=255, blank=True, default="")
    conversation_type = models.CharField(
        max_length=20,
        choices=ExternalMessage.ConversationType.choices,
        default=ExternalMessage.ConversationType.UNKNOWN,
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.UNAUTHORIZED
    )
    is_available = models.BooleanField(default=True)
    collection_enabled = models.BooleanField(default=False)
    upload_enabled = models.BooleanField(default=False)
    ai_analysis_enabled = models.BooleanField(default=False)
    authorized_at = models.DateTimeField(null=True, blank=True)
    paused_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "conversation_authorizations"
        ordering = ["conversation_name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "source", "conversation_id"],
                name="uq_conv_auth_user_source_conv",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["unauthorized", "authorized", "paused", "revoked"]),
                name="ck_conv_auth_status",
            ),
            models.CheckConstraint(
                condition=Q(conversation_type__in=["group", "direct", "unknown"]),
                name="ck_conv_auth_type",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"], name="idx_conv_auth_user_status"),
            models.Index(
                fields=["user", "source", "conversation_id"],
                name="idx_conv_auth_user_source_conv",
            ),
            models.Index(fields=["user", "is_available"], name="idx_conv_auth_user_avail"),
        ]

    @property
    def effective_status(self) -> str:
        if not self.is_available:
            return "unavailable"
        return self.status

    def __str__(self) -> str:
        return f"auth:{self.user_id}:{self.conversation_id}:{self.effective_status}"


class ConversationAuthorizationEvent(models.Model):
    """Audit trail for authorization lifecycle changes (no message content)."""

    class Action(models.TextChoices):
        CREATED = "created", "created"
        GRANTED = "granted", "granted"
        UPDATED = "updated", "updated"
        PAUSED = "paused", "paused"
        RESUMED = "resumed", "resumed"
        REVOKED = "revoked", "revoked"
        UNAVAILABLE = "unavailable", "unavailable"
        RESTORED = "restored", "restored"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversation_authorization_events",
    )
    authorization = models.ForeignKey(
        ConversationAuthorization,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="events",
    )
    source_kind = models.CharField(max_length=30)
    conversation_id = models.CharField(max_length=255)
    action = models.CharField(max_length=20, choices=Action.choices)
    actor = models.CharField(max_length=20, default="user")
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "conversation_authorization_events"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    action__in=[
                        "created",
                        "granted",
                        "updated",
                        "paused",
                        "resumed",
                        "revoked",
                        "unavailable",
                        "restored",
                    ]
                ),
                name="ck_conv_auth_event_action",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "created_at"], name="idx_conv_auth_event_user"
            ),
            models.Index(
                fields=["authorization", "created_at"],
                name="idx_conv_auth_event_auth",
            ),
            models.Index(
                fields=["user", "source_kind", "conversation_id"],
                name="idx_conv_auth_event_conv",
            ),
        ]

    def __str__(self) -> str:
        return f"auth-event:{self.action}:{self.conversation_id}"
