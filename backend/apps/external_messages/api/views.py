from __future__ import annotations

from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination

from ..models import ExternalMessage
from ..selectors import get_message, get_sync_record, list_messages
from ..serializers import (
    ExternalMessageSerializer,
    IngestItemSerializer,
    IngestRequestSerializer,
    IngestResponseSerializer,
    MessageInsightConfirmResponseSerializer,
    MessageInsightSerializer,
    MessageSyncRecordSerializer,
    MessageSyncRequestSerializer,
)
from ..services import create_sync_record, get_or_create_source, ingest_item


class MessageIngestView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=IngestRequestSerializer,
        responses={200: IngestResponseSerializer},
        operation_id="messages_ingest",
    )
    def post(self, request):
        serializer = IngestRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        source_kind = serializer.validated_data["source"]
        source = get_or_create_source(request.user, source_kind)

        accepted = duplicates = rejected = 0
        results = []
        for raw in serializer.validated_data["items"]:
            item = IngestItemSerializer(data=raw)
            if not item.is_valid():
                rejected += 1
                client_id = raw.get("client_message_id")
                results.append(
                    {
                        "client_message_id": client_id if isinstance(client_id, str) else None,
                        "id": None,
                        "status": "rejected",
                        "error_code": "VALIDATION_ERROR",
                    }
                )
                continue
            status, message, error_code = ingest_item(
                request.user, source, item.validated_data
            )
            if status == "created":
                accepted += 1
            elif status == "duplicate":
                duplicates += 1
            else:
                rejected += 1
            results.append(
                {
                    "client_message_id": item.validated_data.get("client_message_id"),
                    "id": message.id if message else None,
                    "status": status,
                    "error_code": error_code,
                }
            )
        return Response(
            {
                "accepted": accepted,
                "duplicates": duplicates,
                "rejected": rejected,
                "results": results,
            }
        )


class MessageListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ExternalMessageSerializer(many=True)},
        operation_id="messages_list",
    )
    def get(self, request):
        since = parse_datetime(request.query_params.get("since", "")) if request.query_params.get("since") else None
        before = parse_datetime(request.query_params.get("before", "")) if request.query_params.get("before") else None
        queryset = list_messages(
            request.user,
            source=request.query_params.get("source"),
            app_package=request.query_params.get("app_package"),
            conversation_id=request.query_params.get("conversation_id"),
            ai_status=request.query_params.get("ai_status"),
            since=since,
            before=before,
            search=request.query_params.get("search"),
        )
        ordering = request.query_params.get("ordering")
        if ordering in {"received_at", "-received_at", "created_at", "-created_at"}:
            queryset = queryset.order_by(ordering, "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            ExternalMessageSerializer(page, many=True).data
        )


class MessageDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ExternalMessageSerializer},
        operation_id="messages_detail",
    )
    def get(self, request, message_id: int):
        message = get_message(request.user, message_id)
        if message is None:
            raise AppError(
                code=error_codes.MESSAGE_NOT_FOUND,
                message="消息不存在",
                status=404,
            )
        return Response(ExternalMessageSerializer(message).data)


class MessageSyncListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MessageSyncRecordSerializer(many=True)},
        operation_id="messages_sync_records_list",
    )
    def get(self, request):
        queryset = request.user.message_sync_records.select_related("source").order_by(
            "-created_at", "-id"
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            MessageSyncRecordSerializer(page, many=True).data
        )

    @extend_schema(
        request=MessageSyncRequestSerializer,
        responses={201: MessageSyncRecordSerializer},
        operation_id="messages_sync_records_create",
    )
    def post(self, request):
        serializer = MessageSyncRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = create_sync_record(
            request.user, serializer.validated_data["source"], serializer.validated_data
        )
        return Response(MessageSyncRecordSerializer(record).data, status=201)


class MessageSyncDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MessageSyncRecordSerializer},
        operation_id="messages_sync_record_detail",
    )
    def get(self, request, sync_id: int):
        record = get_sync_record(request.user, sync_id)
        if record is None:
            raise AppError(
                code=error_codes.SYNC_NOT_FOUND,
                message="同步记录不存在",
                status=404,
            )
        return Response(MessageSyncRecordSerializer(record).data)


class MessageInsightListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MessageInsightSerializer(many=True)},
        operation_id="messages_insights_list",
    )
    def get(self, request):
        from ..models import MessageInsight

        queryset = MessageInsight.objects.filter(user=request.user).select_related("message")
        status = request.query_params.get("status")
        kind = request.query_params.get("kind")
        message_id = request.query_params.get("message_id")
        if status:
            queryset = queryset.filter(status=status)
        if kind:
            queryset = queryset.filter(kind=kind)
        if message_id:
            queryset = queryset.filter(message_id=message_id)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            MessageInsightSerializer(page, many=True).data
        )


class MessageInsightConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: MessageInsightConfirmResponseSerializer},
        operation_id="messages_insight_confirm",
    )
    def post(self, request, insight_id: int):
        from apps.memory.models import MemoryEntry
        from apps.tasks.models import Task

        from ..analysis import confirm_insight
        from ..models import MessageInsight

        insight = MessageInsight.objects.filter(
            user=request.user, id=insight_id
        ).select_related("message").first()
        if insight is None:
            raise AppError(
                code=error_codes.INSIGHT_NOT_FOUND,
                message="洞察不存在",
                status=404,
            )
        result = confirm_insight(insight)
        body = {"insight": MessageInsightSerializer(insight).data}
        if isinstance(result, Task):
            body.update({"result_type": "task", "task_id": result.id})
        elif isinstance(result, MemoryEntry):
            body.update({"result_type": "memory", "memory_entry_id": result.id})
        else:
            body.update({"result_type": "insight"})
        return Response(body)


class MessageInsightIgnoreView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: MessageInsightSerializer},
        operation_id="messages_insight_ignore",
    )
    def post(self, request, insight_id: int):
        from ..analysis import ignore_insight
        from ..models import MessageInsight

        insight = MessageInsight.objects.filter(
            user=request.user, id=insight_id
        ).select_related("message").first()
        if insight is None:
            raise AppError(
                code=error_codes.INSIGHT_NOT_FOUND,
                message="洞察不存在",
                status=404,
            )
        ignore_insight(insight)
        return Response(MessageInsightSerializer(insight).data)
