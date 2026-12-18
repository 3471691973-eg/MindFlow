from __future__ import annotations

from django.db.models import Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination

from ..models import (
    ConversationAuthorization,
    ConversationAuthorizationEvent,
    MessageSyncRecord,
)
from ..m7 import authorization as auth_service
from ..serializers import (
    AuthorizationActionSerializer,
    AuthorizationUpdateSerializer,
    ConversationAuthorizationEventSerializer,
    ConversationAuthorizationSerializer,
    ConversationAuthorizationSyncResponseSerializer,
    ConversationSyncRequestSerializer,
)


def _get_authorization(user, authorization_id: int) -> ConversationAuthorization:
    auth = (
        ConversationAuthorization.objects.select_related("source", "user")
        .filter(user=user, id=authorization_id)
        .first()
    )
    if auth is None:
        raise AppError(
            code=error_codes.AUTHORIZATION_NOT_FOUND,
            message="会话授权不存在",
            status=404,
        )
    return auth


def _sync_map(user, auths):
    keys = {(auth.source.kind, auth.conversation_id) for auth in auths}
    result = {}
    if not keys:
        return result
    conversation_ids = [conv_id for _kind, conv_id in keys]
    records = (
        MessageSyncRecord.objects.select_related("source")
        .filter(user=user, conversation_id__in=conversation_ids)
        .order_by("-created_at", "-id")
    )
    for record in records:
        if record.source is None or record.conversation_id is None:
            continue
        key = (record.source.kind, record.conversation_id)
        if key in keys and key not in result:
            result[key] = record
    return result


def _serialize(user, auths_or_auth, *, many: bool = False):
    if many:
        auths = list(auths_or_auth)
        return ConversationAuthorizationSerializer(
            auths,
            many=True,
            context={"latest_sync": _sync_map(user, auths)},
        ).data
    return ConversationAuthorizationSerializer(
        auths_or_auth,
        context={"latest_sync": _sync_map(user, [auths_or_auth])},
    ).data


class ConversationAuthorizationListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ConversationAuthorizationSerializer(many=True)},
        operation_id="messages_conversation_authorizations_list",
    )
    def get(self, request):
        queryset = ConversationAuthorization.objects.filter(
            user=request.user
        ).select_related("source")
        status = request.query_params.get("status")
        source = request.query_params.get("source")
        conversation_id = request.query_params.get("conversation_id")
        search = request.query_params.get("search")
        if status:
            if status == "unavailable":
                queryset = queryset.filter(is_available=False)
            else:
                queryset = queryset.filter(is_available=True, status=status)
        if source:
            queryset = queryset.filter(source__kind=source)
        if conversation_id:
            queryset = queryset.filter(conversation_id=conversation_id)
        if search:
            queryset = queryset.filter(
                Q(conversation_name__icontains=search)
                | Q(conversation_id__icontains=search)
            )
        queryset = queryset.order_by("conversation_name", "id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(_serialize(request.user, page, many=True))


class ConversationAuthorizationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ConversationAuthorizationSerializer},
        operation_id="messages_conversation_authorization_detail",
    )
    def get(self, request, authorization_id: int):
        auth = _get_authorization(request.user, authorization_id)
        return Response(_serialize(request.user, auth))

    @extend_schema(
        request=AuthorizationUpdateSerializer,
        responses={200: ConversationAuthorizationSerializer},
        operation_id="messages_conversation_authorization_update",
    )
    def patch(self, request, authorization_id: int):
        auth = _get_authorization(request.user, authorization_id)
        serializer = AuthorizationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        reason = data.pop("reason", "")
        auth = auth_service.update_permissions(
            request.user, auth, data, reason=reason
        )
        auth.refresh_from_db()
        return Response(_serialize(request.user, auth))


class ConversationAuthorizationSyncView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ConversationSyncRequestSerializer,
        responses={200: ConversationAuthorizationSyncResponseSerializer},
        operation_id="messages_conversation_authorizations_sync",
    )
    def post(self, request):
        serializer = ConversationSyncRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        auth_service.register_conversations(
            request.user,
            data["source"],
            [
                {
                    "conversation_id": item["conversation_id"],
                    "name": item.get("name", ""),
                    "type": item.get("type", "unknown"),
                    "available": item.get("available", True),
                }
                for item in data["conversations"]
            ],
            complete=data.get("complete", True),
        )
        all_auths = list(
            ConversationAuthorization.objects.filter(
                user=request.user, source__kind=data["source"]
            ).select_related("source")
        )
        return Response(
            {
                "synced": len(all_auths),
                "authorizations": _serialize(request.user, all_auths, many=True),
            }
        )


class ConversationAuthorizationActionView(APIView):
    """Shared action handler with explicit operation schema per subclass."""

    permission_classes = [IsAuthenticated]
    action_name = ""

    def perform(self, request, auth):
        raise NotImplementedError

    def post(self, request, authorization_id: int):
        auth = _get_authorization(request.user, authorization_id)
        serializer = AuthorizationActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        reason = data.pop("reason", "")
        auth = self.perform(request, auth, data, reason)
        auth.refresh_from_db()
        return Response(_serialize(request.user, auth))


class ConversationAuthorizationGrantView(ConversationAuthorizationActionView):
    action_name = "grant"

    @extend_schema(
        request=AuthorizationActionSerializer,
        responses={200: ConversationAuthorizationSerializer},
        operation_id="messages_conversation_authorizations_grant",
    )
    def post(self, request, authorization_id: int):
        return super().post(request, authorization_id)

    def perform(self, request, auth, data, reason):
        return auth_service.grant(request.user, auth, data, reason=reason)


class ConversationAuthorizationPauseView(ConversationAuthorizationActionView):
    action_name = "pause"

    @extend_schema(
        request=AuthorizationActionSerializer,
        responses={200: ConversationAuthorizationSerializer},
        operation_id="messages_conversation_authorizations_pause",
    )
    def post(self, request, authorization_id: int):
        return super().post(request, authorization_id)

    def perform(self, request, auth, data, reason):
        return auth_service.pause(request.user, auth, reason=reason)


class ConversationAuthorizationResumeView(ConversationAuthorizationActionView):
    action_name = "resume"

    @extend_schema(
        request=AuthorizationActionSerializer,
        responses={200: ConversationAuthorizationSerializer},
        operation_id="messages_conversation_authorizations_resume",
    )
    def post(self, request, authorization_id: int):
        return super().post(request, authorization_id)

    def perform(self, request, auth, data, reason):
        return auth_service.resume(request.user, auth, reason=reason)


class ConversationAuthorizationRevokeView(ConversationAuthorizationActionView):
    action_name = "revoke"

    @extend_schema(
        request=AuthorizationActionSerializer,
        responses={200: ConversationAuthorizationSerializer},
        operation_id="messages_conversation_authorizations_revoke",
    )
    def post(self, request, authorization_id: int):
        return super().post(request, authorization_id)

    def perform(self, request, auth, data, reason):
        return auth_service.revoke(request.user, auth, reason=reason)


class ConversationAuthorizationEventListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ConversationAuthorizationEventSerializer(many=True)},
        operation_id="messages_conversation_authorization_events_list",
    )
    def get(self, request):
        queryset = ConversationAuthorizationEvent.objects.filter(user=request.user)
        authorization_id = request.query_params.get("authorization_id")
        conversation_id = request.query_params.get("conversation_id")
        action = request.query_params.get("action")
        source = request.query_params.get("source")
        if authorization_id:
            queryset = queryset.filter(authorization_id=authorization_id)
        if conversation_id:
            queryset = queryset.filter(conversation_id=conversation_id)
        if action:
            queryset = queryset.filter(action=action)
        if source:
            queryset = queryset.filter(source_kind=source)
        queryset = queryset.order_by("-created_at", "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            ConversationAuthorizationEventSerializer(page, many=True).data
        )
