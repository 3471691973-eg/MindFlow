from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.external_messages.serializers import EvidenceMessageSerializer

from .models import Task


class TaskSerializer(serializers.ModelSerializer):
    project_id = serializers.IntegerField(read_only=True)
    project_name = serializers.SerializerMethodField()

    @extend_schema_field(OpenApiTypes.STR)
    def get_project_name(self, obj):
        return obj.project.name if obj.project_id and obj.project else None

    class Meta:
        model = Task
        fields = [
            "id",
            "title",
            "description",
            "status",
            "priority",
            "due_at",
            "due_expression",
            "due_precision",
            "assignee_type",
            "assignee_name",
            "project_id",
            "project_name",
            "source",
            "source_message_id",
            "ai_generated",
            "confidence",
            "completed_at",
            "created_at",
            "updated_at",
        ]


class TaskCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    priority = serializers.ChoiceField(choices=Task.Priority.choices, required=False)
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    due_expression = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default=""
    )
    due_precision = serializers.ChoiceField(
        choices=[
            "explicit_date",
            "relative",
            "vague",
            "unknown",
        ],
        required=False,
        default="unknown",
    )
    assignee_type = serializers.ChoiceField(
        choices=["current_user", "other", "unassigned"],
        required=False,
        default="unassigned",
    )
    assignee_name = serializers.CharField(
        max_length=200, required=False, allow_blank=True, allow_null=True
    )
    project_id = serializers.IntegerField(required=False, allow_null=True)
    source_message_id = serializers.IntegerField(required=False, allow_null=True)
    client_request_id = serializers.UUIDField(required=False, allow_null=True)


class TaskUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    priority = serializers.ChoiceField(choices=Task.Priority.choices, required=False)
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    due_expression = serializers.CharField(
        max_length=200, required=False, allow_blank=True
    )
    due_precision = serializers.ChoiceField(
        choices=[
            "explicit_date",
            "relative",
            "vague",
            "unknown",
        ],
        required=False,
    )
    assignee_type = serializers.ChoiceField(
        choices=["current_user", "other", "unassigned"], required=False
    )
    assignee_name = serializers.CharField(
        max_length=200, required=False, allow_blank=True, allow_null=True
    )
    project_id = serializers.IntegerField(required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=[
            Task.Status.SUGGESTED,
            Task.Status.TODO,
            Task.Status.DOING,
            Task.Status.DONE,
            Task.Status.CANCELLED,
        ],
        required=False,
    )


class TaskEvidenceResponseSerializer(serializers.Serializer):
    task_id = serializers.IntegerField()
    messages = EvidenceMessageSerializer(many=True)
