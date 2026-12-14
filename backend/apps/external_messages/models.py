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
    dedup_hash = models.CharField(max_length=64)
    metadata = models.JSONField(default=dict, blank=True)
    attachments = models.JSONField(default=list, blank=True)
    ai_status = models.CharField(
        max_length=20,
        choices=AIStatus.choices,
        default=AIStatus.PENDING,
    )
    ai_processed_at = models.DateTimeField(null=True, blank=True)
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
