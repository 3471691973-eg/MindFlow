"""Task model for AI-extracted suggestions and user-managed tasks."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q


class Task(models.Model):
    class Status(models.TextChoices):
        SUGGESTED = "suggested", "suggested"
        TODO = "todo", "todo"
        DOING = "doing", "doing"
        DONE = "done", "done"
        CANCELLED = "cancelled", "cancelled"

    class Priority(models.TextChoices):
        LOW = "low", "low"
        MEDIUM = "medium", "medium"
        HIGH = "high", "high"

    class Source(models.TextChoices):
        MANUAL = "manual", "manual"
        AI_EXTRACTION = "ai_extraction", "ai_extraction"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUGGESTED)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.MEDIUM)
    due_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    source_insight = models.ForeignKey(
        "external_messages.MessageInsight",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
    source_message_id = models.BigIntegerField(null=True, blank=True)
    confidence = models.FloatField(default=0.0)
    ai_generated = models.BooleanField(default=False)
    client_request_id = models.UUIDField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tasks"
        ordering = ["status", "-created_at"]
        indexes = [
            models.Index(fields=["user", "status"], name="idx_tasks_user_status"),
            models.Index(fields=["user", "due_at"], name="idx_tasks_user_due"),
            models.Index(fields=["user", "updated_at"], name="idx_tasks_user_updated"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "client_request_id"],
                condition=Q(client_request_id__isnull=False),
                name="uq_tasks_user_client_request",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.status}:{self.title[:40]}"
