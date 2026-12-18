from __future__ import annotations

import uuid

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import ExternalMessage, MessageInsight, MessageSource, MessageSyncRecord

ALLOWED_INGEST_SOURCES = {
    MessageSource.Kind.ANDROID_NOTIFICATION,
    MessageSource.Kind.ANDROID_SHARE,
    MessageSource.Kind.DINGTALK,
}


class IngestItemSerializer(serializers.Serializer):
    client_message_id = serializers.UUIDField(required=False, allow_null=True)
    external_id = serializers.CharField(required=False, allow_blank=True, max_length=255)
    app_package = serializers.CharField(required=False, allow_blank=True, max_length=255)
    app_name = serializers.CharField(required=False, allow_blank=True, max_length=100)
    sender_id = serializers.CharField(required=False, allow_blank=True, max_length=255)
    sender_name = serializers.CharField(required=False, allow_blank=True, max_length=200)
    conversation_id = serializers.CharField(required=False, allow_blank=True, max_length=255)
    conversation_type = serializers.ChoiceField(
        choices=ExternalMessage.ConversationType.choices,
        required=False,
    )
    conversation_title = serializers.CharField(required=False, allow_blank=True, max_length=255)
    content = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    content_type = serializers.ChoiceField(
        choices=ExternalMessage.ContentType.choices,
        required=False,
        default=ExternalMessage.ContentType.TEXT,
    )
    received_at = serializers.DateTimeField()
    sent_at = serializers.DateTimeField(required=False, allow_null=True)
    is_edited = serializers.BooleanField(required=False, default=False)
    edited_at = serializers.DateTimeField(required=False, allow_null=True)
    is_recalled = serializers.BooleanField(required=False, default=False)
    recalled_at = serializers.DateTimeField(required=False, allow_null=True)
    metadata = serializers.DictField(required=False, default=dict)
    attachments = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list,
    )

    def validate_metadata(self, value):
        if len(value) > 20:
            raise serializers.ValidationError("metadata 最多 20 个键")
        for key, item in value.items():
            if not isinstance(key, str):
                raise serializers.ValidationError("metadata 键必须是字符串")
            if not isinstance(item, (str, int, float, bool)) and item is not None:
                raise serializers.ValidationError("metadata 值只能是字符串/数字/布尔/null")
        return value

    def validate(self, attrs):
        content_type = attrs.get("content_type", ExternalMessage.ContentType.TEXT)
        content = attrs.get("content", "")
        if content_type == ExternalMessage.ContentType.TEXT and not content.strip():
            raise serializers.ValidationError({"content": "text 类型 content 不能为空"})
        if not attrs.get("client_message_id") and not attrs.get("external_id"):
            raise serializers.ValidationError(
                {"external_id": "client_message_id 与 external_id 至少提供一个"}
            )
        return attrs


class IngestRequestSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=sorted(ALLOWED_INGEST_SOURCES))
    # Items are validated individually in the view so one bad item returns
    # status=rejected without failing the whole batch (API §10.3).
    items = serializers.ListField(child=serializers.DictField(), allow_empty=False)

    def validate_items(self, value):
        if len(value) > 100:
            raise serializers.ValidationError("items 最多 100 条")
        return value


class IngestResultSerializer(serializers.Serializer):
    client_message_id = serializers.UUIDField(allow_null=True)
    id = serializers.IntegerField(allow_null=True)
    status = serializers.ChoiceField(choices=["created", "duplicate", "rejected"])
    error_code = serializers.CharField(allow_null=True, allow_blank=True)


class IngestResponseSerializer(serializers.Serializer):
    accepted = serializers.IntegerField()
    duplicates = serializers.IntegerField()
    rejected = serializers.IntegerField()
    results = IngestResultSerializer(many=True)


class ExternalMessageSerializer(serializers.ModelSerializer):
    source = serializers.CharField(source="source.kind")
    class Meta:
        model = ExternalMessage
        fields = [
            "id",
            "source",
            "app_package",
            "app_name",
            "sender_id",
            "sender_name",
            "conversation_id",
            "conversation_type",
            "conversation_title",
            "content",
            "content_type",
            "received_at",
            "sent_at",
            "is_edited",
            "edited_at",
            "is_recalled",
            "recalled_at",
            "attachments",
            "metadata",
            "ai_status",
            "filter_reason",
            "created_at",
        ]


class MessageSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageSource
        fields = ["id", "kind", "name", "is_enabled", "created_at", "updated_at"]


class MessageSyncRequestSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=[MessageSource.Kind.DINGTALK, MessageSource.Kind.FEISHU])
    mode = serializers.ChoiceField(choices=MessageSyncRecord.Mode.choices)
    conversation_id = serializers.CharField(required=False, allow_blank=True, max_length=255)
    status = serializers.ChoiceField(choices=MessageSyncRecord.Status.choices, required=False)
    cursor = serializers.DictField(required=False, default=dict)
    items_fetched = serializers.IntegerField(required=False, min_value=0, default=0)
    items_created = serializers.IntegerField(required=False, min_value=0, default=0)
    duplicates = serializers.IntegerField(required=False, min_value=0, default=0)
    failures = serializers.IntegerField(required=False, min_value=0, default=0)
    complete = serializers.BooleanField(required=False, default=False)
    error_code = serializers.CharField(required=False, allow_blank=True, max_length=50)
    error_message = serializers.CharField(required=False, allow_blank=True, max_length=500)


class MessageSyncRecordSerializer(serializers.ModelSerializer):
    source = serializers.CharField(source="source.kind")

    class Meta:
        model = MessageSyncRecord
        fields = [
            "id",
            "source",
            "mode",
            "conversation_id",
            "status",
            "cursor",
            "items_fetched",
            "items_created",
            "duplicates",
            "failures",
            "complete",
            "error_code",
            "error_message",
            "started_at",
            "finished_at",
            "created_at",
            "updated_at",
        ]


class MessageInsightSerializer(serializers.ModelSerializer):
    message_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = MessageInsight
        fields = [
            "id",
            "message_id",
            "kind",
            "title",
            "content",
            "reason",
            "confidence",
            "payload",
            "status",
            "created_at",
            "updated_at",
        ]


# ---------------------------------------------------------------------------
# M7: context intelligence serializers
# ---------------------------------------------------------------------------

from .models import (  # noqa: E402
    AIInsight,
    AnalysisFeedback,
    AnalysisRun,
    ConversationContext,
    EvidenceReference,
    TaskCandidate,
)


class EvidenceMessageSerializer(serializers.ModelSerializer):
    source = serializers.CharField(source="source.kind")

    class Meta:
        model = ExternalMessage
        fields = [
            "id",
            "external_id",
            "source",
            "conversation_id",
            "conversation_type",
            "conversation_title",
            "sender_id",
            "sender_name",
            "content",
            "content_type",
            "sent_at",
            "received_at",
            "is_edited",
            "is_recalled",
            "attachments",
            "ai_status",
        ]


class EvidenceReferenceSerializer(serializers.ModelSerializer):
    message = EvidenceMessageSerializer(read_only=True)

    class Meta:
        model = EvidenceReference
        fields = ["id", "evidence_role", "evidence_type", "position", "message"]


class ProjectBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    keywords = serializers.ListField(child=serializers.CharField(), read_only=True)


class TaskBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    title = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    priority = serializers.CharField(read_only=True)
    due_at = serializers.DateTimeField(read_only=True, allow_null=True)
    project_id = serializers.IntegerField(read_only=True, allow_null=True)


class AIInsightSerializer(serializers.ModelSerializer):
    confidence_level = serializers.SerializerMethodField()
    project = ProjectBriefSerializer(read_only=True)
    project_id = serializers.IntegerField(read_only=True)
    evidence = serializers.SerializerMethodField()

    class Meta:
        model = AIInsight
        fields = [
            "id",
            "kind",
            "title",
            "content",
            "reason",
            "severity",
            "time_expression",
            "normalized_at",
            "time_precision",
            "confidence",
            "confidence_level",
            "model_confidence",
            "evidence_count",
            "requires_confirmation",
            "project_id",
            "project",
            "project_confidence",
            "project_status",
            "status",
            "conversation_id",
            "payload",
            "evidence",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(OpenApiTypes.STR)
    def get_confidence_level(self, obj):
        from .m7.confidence import confidence_level

        return confidence_level(obj.confidence)

    @extend_schema_field(EvidenceReferenceSerializer(many=True))
    def get_evidence(self, obj):
        refs = obj.evidence_refs.all()
        return EvidenceReferenceSerializer(refs, many=True).data


class TaskCandidateSerializer(serializers.ModelSerializer):
    confidence_level = serializers.SerializerMethodField()
    project = ProjectBriefSerializer(read_only=True)
    project_id = serializers.IntegerField(read_only=True)
    target_task_id = serializers.IntegerField(read_only=True)
    target_task = TaskBriefSerializer(read_only=True)
    accepted_task_id = serializers.IntegerField(read_only=True)
    evidence = serializers.SerializerMethodField()

    class Meta:
        model = TaskCandidate
        fields = [
            "id",
            "action",
            "status",
            "title",
            "description",
            "reason",
            "assignee_type",
            "assignee_name",
            "due_expression",
            "normalized_due_at",
            "due_precision",
            "priority",
            "project_id",
            "project",
            "project_confidence",
            "project_status",
            "target_task_id",
            "target_task",
            "accepted_task_id",
            "confidence",
            "confidence_level",
            "model_confidence",
            "evidence_count",
            "requires_confirmation",
            "conversation_id",
            "payload",
            "evidence",
            "accepted_at",
            "ignored_at",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(OpenApiTypes.STR)
    def get_confidence_level(self, obj):
        from .m7.confidence import confidence_level

        return confidence_level(obj.confidence)

    @extend_schema_field(EvidenceReferenceSerializer(many=True))
    def get_evidence(self, obj):
        refs = obj.evidence_refs.all()
        return EvidenceReferenceSerializer(refs, many=True).data


class AnalysisRunSerializer(serializers.ModelSerializer):
    source = serializers.CharField(source="source.kind", allow_null=True, read_only=True)

    class Meta:
        model = AnalysisRun
        fields = [
            "id",
            "source",
            "conversation_id",
            "trigger",
            "status",
            "force",
            "message_count",
            "from_message_id",
            "to_message_id",
            "context_version",
            "model",
            "prompt_name",
            "prompt_version",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "attempts",
            "max_attempts",
            "error_code",
            "error_message",
            "result_summary",
            "scheduled_at",
            "started_at",
            "finished_at",
            "created_at",
            "updated_at",
        ]


class ConversationContextSerializer(serializers.ModelSerializer):
    source = serializers.CharField(source="source.kind", read_only=True)

    class Meta:
        model = ConversationContext
        fields = [
            "id",
            "source",
            "conversation_id",
            "conversation_title",
            "conversation_type",
            "analysis_enabled",
            "context_version",
            "pending_analysis",
            "pending_message_count",
            "last_analyzed_message_id",
            "last_analyzed_at",
            "last_message_at",
            "summary",
            "summary_evidence_ids",
            "created_at",
            "updated_at",
        ]


class AnalysisFeedbackSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnalysisFeedback
        fields = [
            "id",
            "action",
            "insight_id",
            "task_candidate_id",
            "before",
            "after",
            "note",
            "fingerprint",
            "semantic_key",
            "created_at",
        ]


class AnalysisTriggerSerializer(serializers.Serializer):
    conversation_id = serializers.CharField(required=False, allow_blank=True, max_length=255)
    source = serializers.CharField(required=False, allow_blank=True, max_length=30)
    force = serializers.BooleanField(required=False, default=False)


class AnalysisContextUpdateSerializer(serializers.Serializer):
    analysis_enabled = serializers.BooleanField()


class MessageInsightConfirmResponseSerializer(serializers.Serializer):
    insight = MessageInsightSerializer()
    result_type = serializers.CharField()
    task_id = serializers.IntegerField(allow_null=True, required=False)
    memory_entry_id = serializers.IntegerField(allow_null=True, required=False)


class AnalysisTriggerResponseSerializer(serializers.Serializer):
    scheduled = serializers.IntegerField()
    runs = AnalysisRunSerializer(many=True)


class AnalysisStatusSerializer(serializers.Serializer):
    context = ConversationContextSerializer()
    latest_run = AnalysisRunSerializer(allow_null=True)
    recent_runs = AnalysisRunSerializer(many=True)


class NoteSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, max_length=500, default="")


class AIInsightDetailSerializer(AIInsightSerializer):
    feedback = AnalysisFeedbackSerializer(many=True, read_only=True)

    class Meta(AIInsightSerializer.Meta):
        fields = AIInsightSerializer.Meta.fields + ["feedback"]


class TaskCandidateUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(required=False, max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    priority = serializers.ChoiceField(
        choices=["low", "medium", "high"], required=False
    )
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    due_expression = serializers.CharField(required=False, allow_blank=True, max_length=200)
    due_precision = serializers.ChoiceField(
        choices=["explicit_date", "relative", "vague", "unknown"], required=False
    )
    assignee_type = serializers.ChoiceField(
        choices=["current_user", "other", "unassigned"], required=False
    )
    assignee_name = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, max_length=200
    )
    project_id = serializers.IntegerField(required=False, allow_null=True)


class TaskCandidateDetailSerializer(TaskCandidateSerializer):
    feedback = AnalysisFeedbackSerializer(many=True, read_only=True)

    class Meta(TaskCandidateSerializer.Meta):
        fields = TaskCandidateSerializer.Meta.fields + ["feedback"]


class AcceptedTaskSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    description = serializers.CharField()
    status = serializers.CharField()
    priority = serializers.CharField()
    due_at = serializers.DateTimeField(allow_null=True)
    due_expression = serializers.CharField()
    due_precision = serializers.CharField()
    assignee_type = serializers.CharField()
    assignee_name = serializers.CharField(allow_null=True)
    project_id = serializers.IntegerField(allow_null=True)
    project_name = serializers.CharField(allow_null=True)
    source = serializers.CharField()
    source_message_id = serializers.IntegerField(allow_null=True)
    ai_generated = serializers.BooleanField()
    confidence = serializers.FloatField()
    completed_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class ProjectDetailBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    description = serializers.CharField()
    goals = serializers.CharField()
    status = serializers.CharField()
    keywords = serializers.ListField(child=serializers.CharField())
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class TaskCandidateAcceptResponseSerializer(serializers.Serializer):
    candidate = TaskCandidateSerializer()
    task = AcceptedTaskSerializer()


WorkbenchWindowSerializer = type(
    "WorkbenchWindowSerializer",
    (serializers.Serializer,),
    {
        "from": serializers.CharField(),
        "to": serializers.CharField(),
    },
)


class WorkbenchSummariesSerializer(serializers.Serializer):
    insights = AIInsightSerializer(many=True)
    conversations = ConversationContextSerializer(many=True)


class WorkbenchProjectSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    status = serializers.CharField()
    keywords = serializers.ListField(child=serializers.CharField())
    pending_insights = serializers.IntegerField()
    pending_task_candidates = serializers.IntegerField()


class WorkbenchCountsSerializer(serializers.Serializer):
    important = serializers.IntegerField()
    risks = serializers.IntegerField()
    task_candidates = serializers.IntegerField()
    summaries = serializers.IntegerField()


class IntelligenceOverviewSerializer(serializers.Serializer):
    window = WorkbenchWindowSerializer()
    summaries = WorkbenchSummariesSerializer()
    important = AIInsightSerializer(many=True)
    risk = AIInsightSerializer(many=True)
    task_candidates = TaskCandidateSerializer(many=True)
    projects = WorkbenchProjectSerializer(many=True)
    analysis_runs = AnalysisRunSerializer(many=True)
    counts = WorkbenchCountsSerializer()


class ProjectFeedSerializer(serializers.Serializer):
    project = ProjectDetailBriefSerializer()
    insights = AIInsightSerializer(many=True)
    task_candidates = TaskCandidateSerializer(many=True)
    tasks = AcceptedTaskSerializer(many=True)


# ---------------------------------------------------------------------------
# M7.2: per-conversation authorization
# ---------------------------------------------------------------------------

from .models import (  # noqa: E402
    ConversationAuthorization,
    ConversationAuthorizationEvent,
)


class ConversationSyncItemSerializer(serializers.Serializer):
    conversation_id = serializers.CharField(max_length=255)
    name = serializers.CharField(required=False, allow_blank=True, max_length=255)
    type = serializers.CharField(required=False, allow_blank=True, max_length=20)
    available = serializers.BooleanField(required=False, default=True)


class ConversationSyncRequestSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=["dingtalk", "feishu"])
    conversations = serializers.ListField(
        child=ConversationSyncItemSerializer(),
        allow_empty=True,
        max_length=500,
    )
    complete = serializers.BooleanField(required=False, default=True)


class AuthorizationUpdateSerializer(serializers.Serializer):
    collection_enabled = serializers.BooleanField(required=False)
    upload_enabled = serializers.BooleanField(required=False)
    ai_analysis_enabled = serializers.BooleanField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300, default="")


class AuthorizationActionSerializer(serializers.Serializer):
    collection_enabled = serializers.BooleanField(required=False)
    upload_enabled = serializers.BooleanField(required=False)
    ai_analysis_enabled = serializers.BooleanField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300, default="")


class ConversationAuthorizationSerializer(serializers.ModelSerializer):
    source = serializers.CharField(source="source.kind", read_only=True)
    status = serializers.SerializerMethodField()
    authorization_status = serializers.CharField(source="status", read_only=True)
    effective_collection = serializers.SerializerMethodField()
    effective_upload = serializers.SerializerMethodField()
    effective_ai_analysis = serializers.SerializerMethodField()
    last_sync_at = serializers.SerializerMethodField()
    last_sync_status = serializers.SerializerMethodField()
    last_sync_error = serializers.SerializerMethodField()

    class Meta:
        model = ConversationAuthorization
        fields = [
            "id",
            "source",
            "conversation_id",
            "conversation_name",
            "conversation_type",
            "status",
            "authorization_status",
            "is_available",
            "collection_enabled",
            "upload_enabled",
            "ai_analysis_enabled",
            "effective_collection",
            "effective_upload",
            "effective_ai_analysis",
            "authorized_at",
            "paused_at",
            "revoked_at",
            "last_sync_at",
            "last_sync_status",
            "last_sync_error",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(OpenApiTypes.STR)
    def get_status(self, obj):
        return obj.effective_status

    def _permissions(self, obj):
        from .m7.authorization import permissions_for

        return permissions_for(obj)

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_effective_collection(self, obj):
        return self._permissions(obj)["collection"]

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_effective_upload(self, obj):
        return self._permissions(obj)["upload"]

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_effective_ai_analysis(self, obj):
        return self._permissions(obj)["ai_analysis"]

    def _sync_record(self, obj):
        mapping = self.context.get("latest_sync") or {}
        return mapping.get((obj.source.kind, obj.conversation_id))

    @extend_schema_field(OpenApiTypes.DATETIME)
    def get_last_sync_at(self, obj):
        record = self._sync_record(obj)
        if record is None:
            return None
        return serializers.DateTimeField().to_representation(record.updated_at or record.created_at)

    @extend_schema_field(OpenApiTypes.STR)
    def get_last_sync_status(self, obj):
        record = self._sync_record(obj)
        return record.status if record is not None else None

    @extend_schema_field(OpenApiTypes.STR)
    def get_last_sync_error(self, obj):
        record = self._sync_record(obj)
        if record is None:
            return None
        return record.error_message or record.error_code


class ConversationAuthorizationEventSerializer(serializers.ModelSerializer):
    authorization_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = ConversationAuthorizationEvent
        fields = [
            "id",
            "authorization_id",
            "source_kind",
            "conversation_id",
            "action",
            "actor",
            "before",
            "after",
            "reason",
            "created_at",
        ]


class ConversationAuthorizationSyncResponseSerializer(serializers.Serializer):
    synced = serializers.IntegerField()
    authorizations = ConversationAuthorizationSerializer(many=True)


class IntelligenceObservabilitySerializer(serializers.Serializer):
    authorizations = serializers.DictField()
    contexts = serializers.DictField()
    analysis_runs = serializers.DictField()
    task_candidates = serializers.DictField()
    messages = serializers.DictField()
    sync_records = serializers.DictField()
