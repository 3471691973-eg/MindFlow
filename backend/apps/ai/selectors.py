from __future__ import annotations

from apps.ai.models import Conversation, Message
from apps.common import error_codes
from apps.common.exceptions import AppError


def get_conversation_for_user(user, conversation_id: int) -> Conversation:
    conversation = Conversation.objects.filter(
        id=conversation_id,
        user=user,
        deleted_at__isnull=True,
    ).first()
    if conversation is None:
        raise AppError(
            code=error_codes.CONVERSATION_NOT_FOUND,
            message="会话不存在",
            status=404,
        )
    return conversation


def list_conversations(user):
    return Conversation.objects.filter(
        user=user,
        deleted_at__isnull=True,
        status=Conversation.Status.ACTIVE,
    ).order_by("-last_message_at", "-updated_at")


def list_messages(conversation: Conversation):
    return Message.objects.filter(conversation=conversation).order_by("created_at", "id")


def get_message_for_user(user, message_id: int) -> Message:
    message = Message.objects.filter(id=message_id, user=user).first()
    if message is None:
        raise AppError(code=error_codes.MESSAGE_NOT_FOUND, message="消息不存在", status=404)
    return message
