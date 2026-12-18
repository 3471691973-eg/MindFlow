"""G1 conversation context window builder.

Context is always scoped to one user and one conversation. Cross-conversation
material is only injected later through explicit retrieval, with source info.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from django.conf import settings
from django.db.models import Q

from ..models import ConversationContext, ExternalMessage


@dataclass
class ContextMessage:
    id: int
    external_id: str | None
    sender_id: str | None
    sender_name: str | None
    conversation_id: str
    conversation_title: str | None
    content: str
    sent_at: datetime
    received_at: datetime
    importance: str = "normal"
    is_context: bool = False
    truncated: bool = False
    attachments: list = field(default_factory=list)
    content_type: str = "text"

    def to_prompt_dict(self) -> dict:
        return {
            "message_id": self.id,
            "sender_name": self.sender_name or "",
            "sender_id": self.sender_id or "",
            "conversation_id": self.conversation_id,
            "conversation_title": self.conversation_title or "",
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "content": self.content,
            "content_type": self.content_type,
            "importance": self.importance,
            "is_context": self.is_context,
            "truncated": self.truncated,
        }


@dataclass
class ContextWindow:
    context: ConversationContext
    version: int
    messages: list[ContextMessage]
    target_ids: list[int]
    truncated_count: int = 0
    char_count: int = 0

    @property
    def message_ids(self) -> list[int]:
        return [item.id for item in self.messages]

    def to_prompt_dicts(self) -> list[dict]:
        return [item.to_prompt_dict() for item in self.messages]


def _message_time(message: ExternalMessage) -> datetime:
    return message.sent_at or message.received_at


def _to_context_message(message: ExternalMessage, *, importance: str = "normal", is_context: bool = False) -> ContextMessage:
    max_chars = settings.M7_ANALYSIS_MAX_MESSAGE_CHARS
    content = message.content or ""
    truncated = len(content) > max_chars
    if truncated:
        content = content[:max_chars]
    return ContextMessage(
        id=message.id,
        external_id=message.external_id,
        sender_id=message.sender_id,
        sender_name=message.sender_name,
        conversation_id=message.conversation_id or "",
        conversation_title=message.conversation_title,
        content=content,
        sent_at=_message_time(message),
        received_at=message.received_at,
        importance=importance,
        is_context=is_context,
        truncated=truncated,
        attachments=message.attachments or [],
        content_type=message.content_type,
    )


def query_conversation_messages(user, source, conversation_id: str, *, include_none=False):
    """Return all non-deleted messages of one user/source/conversation."""
    queryset = ExternalMessage.objects.filter(
        user=user,
        source=source,
        deleted_at__isnull=True,
    )
    if conversation_id.startswith("__none__:"):
        queryset = queryset.filter(conversation_id__isnull=True)
    else:
        queryset = queryset.filter(conversation_id=conversation_id)
    return queryset


def build_context_window(
    context: ConversationContext,
    target_messages: list[ExternalMessage],
    *,
    max_messages: int | None = None,
    max_chars: int | None = None,
    include_history: bool = True,
) -> ContextWindow:
    """Build a bounded window around target messages.

    Target messages are always prioritized; older same-conversation messages
    fill the remaining budget and are dropped oldest-first.
    """
    max_messages = max_messages or settings.M7_ANALYSIS_CONTEXT_MESSAGES
    max_chars = max_chars or settings.M7_ANALYSIS_MAX_CONTEXT_CHARS
    target_by_id = {m.id: m for m in target_messages}
    target_ordered = sorted(
        target_messages,
        key=lambda m: (_message_time(m), m.id),
    )

    history_quota = max(0, max_messages - len(target_ordered))
    history_messages: list[ExternalMessage] = []
    if include_history and history_quota > 0:
        first_time = _message_time(target_ordered[0]) if target_ordered else None
        queryset = query_conversation_messages(
            context.user, context.source, context.conversation_id
        ).exclude(is_recalled=True)
        if first_time is not None:
            queryset = queryset.filter(
                Q(sent_at__lt=first_time)
                | Q(sent_at__isnull=True, received_at__lt=first_time)
            )
        history_messages = list(
            queryset.order_by("-sent_at", "-received_at", "-id")[: history_quota * 3]
        )
        history_messages.sort(key=lambda m: (_message_time(m), m.id))

    selected: list[ExternalMessage] = []
    # Reserve target messages first.
    budget_chars = 0
    target_selected: list[ExternalMessage] = []
    truncated_count = 0
    for message in target_ordered:
        if len(target_selected) >= max_messages:
            truncated_count += 1
            continue
        content_len = min(
            len(message.content or ""), settings.M7_ANALYSIS_MAX_MESSAGE_CHARS
        )
        if target_selected and budget_chars + content_len > max_chars:
            truncated_count += 1
            continue
        target_selected.append(message)
        budget_chars += content_len

    # Fill remaining budget with newest history first, then restore order.
    selected_history: list[ExternalMessage] = []
    remaining = max_messages - len(target_selected)
    for message in reversed(history_messages):
        if remaining <= 0:
            break
        if message.id in target_by_id:
            continue
        content_len = min(
            len(message.content or ""), settings.M7_ANALYSIS_MAX_MESSAGE_CHARS
        )
        if budget_chars + content_len > max_chars:
            truncated_count += 1
            continue
        selected_history.append(message)
        budget_chars += content_len
        remaining -= 1
    selected_history.reverse()
    selected = selected_history + target_selected

    context_messages = []
    for message in selected_history:
        context_messages.append(_to_context_message(message, is_context=True))
    for message in target_selected:
        context_messages.append(_to_context_message(message, is_context=False))

    return ContextWindow(
        context=context,
        version=context.context_version + 1,
        messages=context_messages,
        target_ids=[m.id for m in target_selected],
        truncated_count=truncated_count,
        char_count=sum(len(m.content) for m in context_messages),
    )


def build_nearby_summary(context: ConversationContext, *, limit: int = 5) -> list[dict]:
    """Small serializable view of the context's recent messages for API use."""
    rows = query_conversation_messages(
        context.user, context.source, context.conversation_id
    ).order_by("-sent_at", "-received_at", "-id")[:limit]
    return [
        {
            "id": row.id,
            "sender_name": row.sender_name,
            "content": (row.content or "")[:200],
            "sent_at": (_message_time(row)).isoformat(),
            "is_recalled": row.is_recalled,
        }
        for row in rows
    ]
