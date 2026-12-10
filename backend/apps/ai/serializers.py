from rest_framework import serializers

from .models import Conversation, Message


class ConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Conversation
        fields = (
            "id",
            "title",
            "model",
            "status",
            "last_message_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class MessageSerializer(serializers.ModelSerializer):
    usage = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = (
            "id",
            "role",
            "content",
            "status",
            "model",
            "usage",
            "error_code",
            "created_at",
        )

    def get_usage(self, obj) -> dict | None:
        if obj.prompt_tokens is None and obj.completion_tokens is None and obj.total_tokens is None:
            return None
        return {
            "prompt_tokens": obj.prompt_tokens,
            "completion_tokens": obj.completion_tokens,
            "total_tokens": obj.total_tokens,
        }


class ConversationCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False, allow_blank=True)


class ConversationUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, allow_blank=False)


class SendMessageSerializer(serializers.Serializer):
    content = serializers.CharField(max_length=4000, allow_blank=False)
    client_message_id = serializers.UUIDField(required=False, allow_null=True)


class ChatResponseSerializer(serializers.Serializer):
    user_message = MessageSerializer()
    assistant_message = MessageSerializer(allow_null=True)
    conversation = ConversationSerializer()
