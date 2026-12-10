from __future__ import annotations

from django.conf import settings
from django.utils import timezone

from apps.ai.models import Conversation
from apps.ai.selectors import get_conversation_for_user


def create_conversation(user, *, title: str | None = None) -> Conversation:
    return Conversation.objects.create(
        user=user,
        title=(title or "新对话").strip()[:200] or "新对话",
        model=settings.DEEPSEEK_MODEL,
    )


def update_title(user, conversation_id: int, title: str) -> Conversation:
    conversation = get_conversation_for_user(user, conversation_id)
    conversation.title = title.strip()[:200] or "新对话"
    conversation.save(update_fields=["title", "updated_at"])
    return conversation


def soft_delete(user, conversation_id: int) -> None:
    conversation = get_conversation_for_user(user, conversation_id)
    conversation.status = Conversation.Status.ARCHIVED
    conversation.deleted_at = timezone.now()
    conversation.save(update_fields=["status", "deleted_at", "updated_at"])
