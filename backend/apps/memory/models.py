from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models import Q


class MemoryEntry(models.Model):
    class Category(models.TextChoices):
        IDENTITY = "identity", "identity"
        STUDY = "study", "study"
        GOALS = "goals", "goals"
        PREFERENCE = "preference", "preference"
        PEOPLE = "people", "people"
        CONSTRAINT = "constraint", "constraint"
        STACK = "stack", "stack"
        PROJECT = "project", "project"

    class Status(models.TextChoices):
        ACTIVE = "active", "active"
        ARCHIVED = "archived", "archived"
        SUPERSEDED = "superseded", "superseded"
        EXPIRED = "expired", "expired"

    class SourceType(models.TextChoices):
        USER_STATED = "user_stated", "user_stated"
        SYSTEM_RECORD = "system_record", "system_record"
        AI_INFERRED = "ai_inferred", "ai_inferred"
        HISTORY = "history", "history"
        PENDING_VERIFICATION = "pending_verification", "pending_verification"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_entries",
    )
    category = models.CharField(max_length=20, choices=Category.choices)
    text = models.TextField()
    keywords = ArrayField(
        models.CharField(max_length=50),
        default=list,
        blank=True,
    )
    importance = models.PositiveSmallIntegerField(default=5)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    source_type = models.CharField(
        max_length=30,
        choices=SourceType.choices,
        default=SourceType.USER_STATED,
    )
    source_conversation = models.ForeignKey(
        "ai.Conversation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    source_message = models.ForeignKey(
        "ai.Message",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    evidence = models.CharField(max_length=120, blank=True, default="")
    never_mention = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    content_hash = models.CharField(max_length=64)
    superseded_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="superseded_entries",
    )
    conflict_group = models.UUIDField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "memory_entries"
        ordering = ["-importance", "-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "content_hash"],
                condition=Q(status="active", deleted_at__isnull=True),
                name="uq_memory_entry_active_hash",
            ),
            models.CheckConstraint(
                condition=Q(importance__gte=1, importance__lte=10),
                name="ck_memory_entry_importance",
            ),
            models.CheckConstraint(
                condition=Q(category__in=["identity", "study", "goals", "preference", "people", "constraint", "stack", "project"]),
                name="ck_memory_entry_category",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["active", "archived", "superseded", "expired"]),
                name="ck_memory_entry_status",
            ),
            models.CheckConstraint(
                condition=Q(source_type__in=["user_stated", "system_record", "ai_inferred", "history", "pending_verification"]),
                name="ck_memory_entry_source_type",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "status", "category", "importance"],
                name="idx_mem_user_status_cat_imp",
            ),
            models.Index(fields=["user", "updated_at"], name="idx_mem_user_updated"),
            models.Index(fields=["source_message"], name="idx_mem_source_message"),
            GinIndex(fields=["keywords"], name="idx_mem_keywords_gin"),
        ]

    def __str__(self) -> str:
        return self.text[:60]


class MemoryProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_profile",
    )
    content = models.TextField(blank=True, default="")
    version = models.PositiveIntegerField(default=0)
    source_entry_ids = models.JSONField(default=list, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_profiles"

    def __str__(self) -> str:
        return f"profile:{self.user_id}:v{self.version}"


class MemoryProfileSnapshot(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_profile_snapshots",
    )
    version = models.PositiveIntegerField()
    content = models.TextField(blank=True, default="")
    source_entry_ids = models.JSONField(default=list, blank=True)
    reason = models.CharField(max_length=50, default="rebuild")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "memory_profile_snapshots"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="idx_mem_snap_user_created"),
        ]


class MemorySettings(models.Model):
    class Mode(models.TextChoices):
        NORMAL = "normal", "normal"
        READONLY = "readonly", "readonly"
        OFF = "off", "off"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_settings",
    )
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.NORMAL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_settings"
        constraints = [
            models.CheckConstraint(
                condition=Q(mode__in=["normal", "readonly", "off"]),
                name="ck_memory_settings_mode",
            ),
        ]


class MemoryCandidate(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        CONFIRMED = "confirmed", "confirmed"
        REJECTED = "rejected", "rejected"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_candidates",
    )
    category = models.CharField(max_length=20, choices=MemoryEntry.Category.choices)
    text = models.TextField()
    keywords = ArrayField(
        models.CharField(max_length=50),
        default=list,
        blank=True,
    )
    importance = models.PositiveSmallIntegerField(default=5)
    evidence = models.CharField(max_length=120, blank=True, default="")
    source_type = models.CharField(
        max_length=30,
        choices=MemoryEntry.SourceType.choices,
        default=MemoryEntry.SourceType.USER_STATED,
    )
    source_conversation = models.ForeignKey(
        "ai.Conversation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    source_message = models.ForeignKey(
        "ai.Message",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    content_hash = models.CharField(max_length=64)
    metadata = models.JSONField(default=dict, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_candidates"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "content_hash"],
                condition=Q(status="pending"),
                name="uq_memory_candidate_pending",
            ),
            models.CheckConstraint(
                condition=Q(importance__gte=1, importance__lte=10),
                name="ck_memory_candidate_importance",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"], name="idx_mem_cand_user_status"),
        ]


class MemoryNeverMention(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_never_mention",
    )
    topic = models.CharField(max_length=120)
    topic_hash = models.CharField(max_length=64)
    source_entry = models.ForeignKey(
        MemoryEntry,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "memory_never_mention"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "topic_hash"],
                name="uq_memory_never_mention_user_topic",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "created_at"], name="idx_mem_never_user_created"),
        ]


class MemoryExtractionJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        PROCESSING = "processing", "processing"
        SUCCEEDED = "succeeded", "succeeded"
        FAILED = "failed", "failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_extraction_jobs",
    )
    user_message = models.OneToOneField(
        "ai.Message",
        on_delete=models.CASCADE,
        related_name="memory_extraction_job",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    error_code = models.CharField(max_length=50, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_extraction_jobs"
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["user", "status"], name="idx_mem_job_user_status"),
            models.Index(fields=["status", "updated_at"], name="idx_mem_job_status_updated"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["pending", "processing", "succeeded", "failed"]),
                name="ck_memory_job_status",
            ),
        ]


class MemoryAuditLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_audit_logs",
    )
    action = models.CharField(max_length=50)
    target_type = models.CharField(max_length=50)
    target_id = models.CharField(max_length=64, blank=True, default="")
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "memory_audit_logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="idx_mem_audit_user_created"),
        ]
