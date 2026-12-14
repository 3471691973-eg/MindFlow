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
    confidence = models.FloatField(default=1.0)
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
                condition=Q(confidence__gte=0, confidence__lte=1),
                name="ck_memory_entry_confidence",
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
    # Nullable per-user overrides; ``null`` means "use the server default".
    auto_write_enabled = models.BooleanField(null=True, blank=True)
    auto_write_threshold = models.FloatField(null=True, blank=True)
    pending_threshold = models.FloatField(null=True, blank=True)
    dreaming_enabled = models.BooleanField(null=True, blank=True)
    retrieval_top_k = models.PositiveSmallIntegerField(null=True, blank=True)
    max_active_entries = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_settings"
        constraints = [
            models.CheckConstraint(
                condition=Q(mode__in=["normal", "readonly", "off"]),
                name="ck_memory_settings_mode",
            ),
            models.CheckConstraint(
                condition=Q(
                    auto_write_threshold__isnull=True
                )
                | Q(auto_write_threshold__gte=0, auto_write_threshold__lte=1),
                name="ck_memory_settings_auto_threshold",
            ),
            models.CheckConstraint(
                condition=Q(pending_threshold__isnull=True)
                | Q(pending_threshold__gte=0, pending_threshold__lte=1),
                name="ck_memory_settings_pending_threshold",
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
    confidence = models.FloatField(default=0.0)
    basis = models.CharField(max_length=20, default="explicit")
    scope = models.CharField(max_length=20, default="self")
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
            models.CheckConstraint(
                condition=Q(confidence__gte=0, confidence__lte=1),
                name="ck_memory_candidate_confidence",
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


class MemoryDreamingState(models.Model):
    """Per-user dreaming cursor. ``last_message_id`` is the id of the last
    user message fully processed; it only advances after a successful run."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_dreaming_state",
    )
    last_message_id = models.BigIntegerField(null=True, blank=True)
    last_message_created_at = models.DateTimeField(null=True, blank=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_dreaming_states"

    def __str__(self) -> str:
        return f"dreaming-state:{self.user_id}:{self.last_message_id}"


class MemoryDreamingRun(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        RUNNING = "running", "running"
        SUCCEEDED = "succeeded", "succeeded"
        FAILED = "failed", "failed"
        PARTIAL = "partial", "partial"

    class Trigger(models.TextChoices):
        MANUAL = "manual", "manual"
        SCHEDULED = "scheduled", "scheduled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_dreaming_runs",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    trigger = models.CharField(max_length=20, choices=Trigger.choices, default=Trigger.MANUAL)
    cursor_from = models.BigIntegerField(null=True, blank=True)
    cursor_to = models.BigIntegerField(null=True, blank=True)
    counts = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=50, blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_dreaming_runs"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(status__in=["pending", "running"]),
                name="uq_memory_dreaming_active_run",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["pending", "running", "succeeded", "failed", "partial"]),
                name="ck_memory_dreaming_status",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "created_at"], name="idx_mem_dream_user_created"),
            models.Index(fields=["status", "updated_at"], name="idx_mem_dream_status_updated"),
        ]


class MemoryOperation(models.Model):
    """Idempotent, retryable ledger for memory mutations produced asynchronously
    (currently Dreaming). Every mutation still goes through ``write.py``."""

    class OpType(models.TextChoices):
        ADD = "add", "add"
        UPDATE = "update", "update"
        ARCHIVE = "archive", "archive"
        DELETE = "delete", "delete"

    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        PROCESSING = "processing", "processing"
        SUCCEEDED = "succeeded", "succeeded"
        FAILED = "failed", "failed"
        SKIPPED = "skipped", "skipped"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_operations",
    )
    operation_type = models.CharField(max_length=20, choices=OpType.choices)
    target_entry = models.ForeignKey(
        MemoryEntry,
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
    payload = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=120, blank=True, default="")
    idempotency_key = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    error_code = models.CharField(max_length=50, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "memory_operations"
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    operation_type__in=["add", "update", "archive", "delete"]
                ),
                name="ck_memory_operation_type",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=["pending", "processing", "succeeded", "failed", "skipped"]
                ),
                name="ck_memory_operation_status",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"], name="idx_mem_op_user_status"),
            models.Index(fields=["status", "updated_at"], name="idx_mem_op_status_updated"),
        ]


class MemoryVectorDoc(models.Model):
    """Outbox/sync state between PostgreSQL (source of truth) and Qdrant."""

    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        DELETE_PENDING = "delete_pending", "delete_pending"
        PROCESSING = "processing", "processing"
        SYNCED = "synced", "synced"
        DELETED = "deleted", "deleted"
        FAILED = "failed", "failed"

    entry = models.OneToOneField(
        MemoryEntry,
        on_delete=models.CASCADE,
        related_name="vector_doc",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_vector_docs",
    )
    point_id = models.CharField(max_length=64)
    content_hash = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    error_code = models.CharField(max_length=50, blank=True, default="")
    last_synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_vector_docs"
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "pending",
                        "delete_pending",
                        "processing",
                        "synced",
                        "deleted",
                        "failed",
                    ]
                ),
                name="ck_memory_vector_status",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"], name="idx_mem_vec_user_status"),
            models.Index(fields=["status", "updated_at"], name="idx_mem_vec_status_updated"),
            models.Index(fields=["content_hash"], name="idx_mem_vec_content_hash"),
        ]
