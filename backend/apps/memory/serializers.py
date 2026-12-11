from rest_framework import serializers

from apps.memory.models import (
    MemoryAuditLog,
    MemoryCandidate,
    MemoryDreamingRun,
    MemoryEntry,
    MemorySettings,
)


class MemoryEntrySerializer(serializers.ModelSerializer):
    source_conversation_id = serializers.IntegerField(read_only=True)
    source_message_id = serializers.IntegerField(read_only=True)
    superseded_by_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = MemoryEntry
        fields = (
            "id",
            "category",
            "text",
            "keywords",
            "importance",
            "confidence",
            "status",
            "source_type",
            "source_conversation_id",
            "source_message_id",
            "evidence",
            "never_mention",
            "expires_at",
            "superseded_by_id",
            "conflict_group",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class MemoryEntryCreateSerializer(serializers.Serializer):
    text = serializers.CharField()
    category = serializers.ChoiceField(choices=MemoryEntry.Category.choices)
    keywords = serializers.ListField(
        child=serializers.CharField(max_length=50),
        required=False,
        allow_empty=True,
    )
    importance = serializers.IntegerField(min_value=1, max_value=10, default=5)
    confidence = serializers.FloatField(min_value=0, max_value=1, required=False, default=1.0)
    evidence = serializers.CharField(max_length=120, required=False, allow_blank=True)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    never_mention = serializers.BooleanField(required=False, default=False)


class MemoryEntryUpdateSerializer(serializers.Serializer):
    text = serializers.CharField(required=False)
    category = serializers.ChoiceField(choices=MemoryEntry.Category.choices, required=False)
    keywords = serializers.ListField(
        child=serializers.CharField(max_length=50),
        required=False,
        allow_empty=False,
    )
    importance = serializers.IntegerField(min_value=1, max_value=10, required=False)
    evidence = serializers.CharField(max_length=120, required=False, allow_blank=True)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    never_mention = serializers.BooleanField(required=False)
    status = serializers.ChoiceField(choices=MemoryEntry.Status.choices, required=False)


class MemoryCandidateSerializer(serializers.ModelSerializer):
    source_conversation_id = serializers.IntegerField(read_only=True)
    source_message_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = MemoryCandidate
        fields = (
            "id",
            "category",
            "text",
            "keywords",
            "importance",
            "confidence",
            "basis",
            "scope",
            "evidence",
            "status",
            "source_type",
            "source_conversation_id",
            "source_message_id",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class MemoryCandidateUpdateSerializer(serializers.Serializer):
    text = serializers.CharField(required=False)
    category = serializers.ChoiceField(choices=MemoryEntry.Category.choices, required=False)
    keywords = serializers.ListField(
        child=serializers.CharField(max_length=50),
        required=False,
        allow_empty=False,
    )
    importance = serializers.IntegerField(min_value=1, max_value=10, required=False)
    evidence = serializers.CharField(max_length=120, required=False, allow_blank=True)


class MemorySettingsSerializer(serializers.ModelSerializer):
    auto_write_threshold = serializers.FloatField(
        required=False, allow_null=True, min_value=0, max_value=1
    )
    pending_threshold = serializers.FloatField(
        required=False, allow_null=True, min_value=0, max_value=1
    )

    class Meta:
        model = MemorySettings
        fields = (
            "mode",
            "auto_write_enabled",
            "auto_write_threshold",
            "pending_threshold",
            "dreaming_enabled",
            "retrieval_top_k",
            "max_active_entries",
            "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        auto = attrs.get("auto_write_threshold", getattr(self.instance, "auto_write_threshold", None))
        pending = attrs.get(
            "pending_threshold", getattr(self.instance, "pending_threshold", None)
        )
        if auto is not None and pending is not None and pending > auto:
            raise serializers.ValidationError(
                {"pending_threshold": ["pending_threshold 不能大于 auto_write_threshold"]}
            )
        return attrs


class MemoryProfileSerializer(serializers.Serializer):
    mode = serializers.CharField()
    content = serializers.CharField()
    version = serializers.IntegerField()
    generated_at = serializers.DateTimeField(allow_null=True)
    usage = serializers.DictField()


class ForgetSerializer(serializers.Serializer):
    scope = serializers.ChoiceField(
        choices=["entry", "turn", "never_mention", "allow_mention", "disable"]
    )
    entry_id = serializers.IntegerField(required=False)
    message_id = serializers.IntegerField(required=False)
    topic = serializers.CharField(max_length=120, required=False, allow_blank=False)

    def validate(self, attrs):
        scope = attrs["scope"]
        if scope == "entry" and not attrs.get("entry_id"):
            raise serializers.ValidationError({"entry_id": ["scope=entry 时需要 entry_id"]})
        if scope == "turn" and not attrs.get("message_id"):
            raise serializers.ValidationError({"message_id": ["scope=turn 时需要 message_id"]})
        if scope == "never_mention" and not attrs.get("entry_id") and not attrs.get("topic"):
            raise serializers.ValidationError(
                {"topic": ["scope=never_mention 时需要 entry_id 或 topic"]}
            )
        if scope == "allow_mention" and not attrs.get("entry_id") and not attrs.get("topic"):
            raise serializers.ValidationError(
                {"topic": ["scope=allow_mention 时需要 entry_id 或 topic"]}
            )
        return attrs


class MemoryAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = MemoryAuditLog
        fields = ("id", "action", "target_type", "target_id", "details", "created_at")
        read_only_fields = fields


class MemoryDreamingRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = MemoryDreamingRun
        fields = (
            "id",
            "status",
            "trigger",
            "cursor_from",
            "cursor_to",
            "counts",
            "error_code",
            "started_at",
            "finished_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class MemorySearchResultSerializer(serializers.Serializer):
    entry = MemoryEntrySerializer()
    score = serializers.FloatField()


class MemorySearchResponseSerializer(serializers.Serializer):
    query = serializers.CharField()
    results = MemorySearchResultSerializer(many=True)


class MemoryVectorStatusSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    available = serializers.BooleanField()
    counts = serializers.DictField()

