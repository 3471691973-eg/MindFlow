from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.ai.selectors import get_conversation_for_user, list_conversations, list_messages
from apps.ai.serializers import (
    ChatResponseSerializer,
    ConversationCreateSerializer,
    ConversationSerializer,
    ConversationUpdateSerializer,
    MessageSerializer,
    SendMessageSerializer,
)
from apps.ai.services.chat import ChatService
from apps.ai.services.conversation import create_conversation, soft_delete, update_title
from apps.common.pagination import StandardPagination


@extend_schema_view(
    get=extend_schema(responses={200: ConversationSerializer(many=True)}, operation_id="ai_conversations_list"),
    post=extend_schema(request=ConversationCreateSerializer, responses={201: ConversationSerializer}, operation_id="ai_conversations_create"),
)
class ConversationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ConversationSerializer(many=True)},
        operation_id="ai_conversations_list",
    )
    def get(self, request):
        paginator = StandardPagination()
        page = paginator.paginate_queryset(list_conversations(request.user), request)
        return paginator.get_paginated_response(
            ConversationSerializer(page, many=True).data
        )

    @extend_schema(
        request=ConversationCreateSerializer,
        responses={201: ConversationSerializer},
        operation_id="ai_conversations_create",
    )
    def post(self, request):
        serializer = ConversationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation = create_conversation(
            request.user,
            title=serializer.validated_data.get("title"),
        )
        return Response(ConversationSerializer(conversation).data, status=201)


@extend_schema_view(
    get=extend_schema(responses={200: ConversationSerializer}, operation_id="ai_conversation_detail"),
    patch=extend_schema(request=ConversationUpdateSerializer, responses={200: ConversationSerializer}, operation_id="ai_conversation_update"),
    delete=extend_schema(responses={204: None}, operation_id="ai_conversation_delete"),
)
class ConversationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ConversationSerializer},
        operation_id="ai_conversation_detail",
    )
    def get(self, request, conversation_id: int):
        conversation = get_conversation_for_user(request.user, conversation_id)
        return Response(ConversationSerializer(conversation).data)

    @extend_schema(
        request=ConversationUpdateSerializer,
        responses={200: ConversationSerializer},
        operation_id="ai_conversation_update",
    )
    def patch(self, request, conversation_id: int):
        serializer = ConversationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation = update_title(
            request.user,
            conversation_id,
            serializer.validated_data["title"],
        )
        return Response(ConversationSerializer(conversation).data)

    @extend_schema(
        responses={204: None},
        operation_id="ai_conversation_delete",
    )
    def delete(self, request, conversation_id: int):
        soft_delete(request.user, conversation_id)
        return Response(status=204)


@extend_schema_view(
    get=extend_schema(responses={200: MessageSerializer(many=True)}, operation_id="ai_conversation_messages_list"),
    post=extend_schema(request=SendMessageSerializer, responses={201: ChatResponseSerializer, 200: ChatResponseSerializer}, operation_id="ai_conversation_send_message"),
)
class ConversationMessagesView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "chat"

    @extend_schema(
        responses={200: MessageSerializer(many=True)},
        operation_id="ai_conversation_messages_list",
    )
    def get(self, request, conversation_id: int):
        conversation = get_conversation_for_user(request.user, conversation_id)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(list_messages(conversation), request)
        return paginator.get_paginated_response(MessageSerializer(page, many=True).data)

    @extend_schema(
        request=SendMessageSerializer,
        responses={201: ChatResponseSerializer, 200: ChatResponseSerializer},
        operation_id="ai_conversation_send_message",
    )
    def post(self, request, conversation_id: int):
        conversation = get_conversation_for_user(request.user, conversation_id)
        serializer = SendMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service = ChatService()
        result = service.send_message(
            user=request.user,
            conversation=conversation,
            content=serializer.validated_data["content"],
            client_message_id=serializer.validated_data.get("client_message_id"),
        )
        body = {
            "user_message": MessageSerializer(result.user_message).data,
            "assistant_message": (
                MessageSerializer(result.assistant_message).data
                if result.assistant_message is not None
                else None
            ),
            "conversation": ConversationSerializer(result.conversation).data,
        }
        return Response(body, status=201 if result.created else 200)
