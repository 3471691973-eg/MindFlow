from __future__ import annotations

import uuid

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
            "attachments",
            "metadata",
            "ai_status",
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
