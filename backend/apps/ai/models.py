from django.conf import settings
from django.db import models
from django.db.models import Q


class Conversation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "active"
        ARCHIVED = "archived", "archived"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_conversations",
    )
    title = models.CharField(max_length=200, default="新对话")
    model = models.CharField(max_length=64, default="deepseek-chat")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    last_message_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ai_conversations"
        ordering = ["-last_message_at", "-created_at"]
        indexes = [
            models.Index(fields=["user", "last_message_at"], name="idx_ai_conv_user_last"),
            models.Index(fields=["user", "status"], name="idx_ai_conv_user_status"),
        ]

    def __str__(self) -> str:
        return self.title


class Message(models.Model):
    class Role(models.TextChoices):
        SYSTEM = "system", "system"
        USER = "user", "user"
        ASSISTANT = "assistant", "assistant"

    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        COMPLETED = "completed", "completed"
        FAILED = "failed", "failed"

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_messages",
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    content = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLETED)
    client_message_id = models.UUIDField(null=True, blank=True)
    model = models.CharField(max_length=64, null=True, blank=True)
    prompt_tokens = models.PositiveIntegerField(null=True, blank=True)
    completion_tokens = models.PositiveIntegerField(null=True, blank=True)
    total_tokens = models.PositiveIntegerField(null=True, blank=True)
    error_code = models.CharField(max_length=50, null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ai_messages"
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "client_message_id"],
                condition=Q(client_message_id__isnull=False),
                name="uq_ai_messages_conversation_client",
            ),
            models.CheckConstraint(
                condition=Q(role__in=["system", "user", "assistant"]),
                name="ck_ai_messages_role",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["pending", "completed", "failed"]),
                name="ck_ai_messages_status",
            ),
        ]
        indexes = [
            models.Index(fields=["conversation", "created_at"], name="idx_ai_msg_conv_created"),
            models.Index(fields=["user", "created_at"], name="idx_ai_msg_user_created"),
        ]

    def __str__(self) -> str:
        return f"{self.role}: {self.content[:40]}"
