from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.ai.llm import get_llm_client
from apps.ai.llm.base import LLMContextError, LLMError
from apps.ai.models import Conversation, Message
from apps.ai.services.context import build_context
from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.memory.services.extraction_jobs import enqueue_extraction_job
from apps.memory.services.settings import get_mode

logger = logging.getLogger(__name__)


@dataclass
class ChatResult:
    user_message: Message
    assistant_message: Message
    conversation: Conversation
    created: bool


class ChatService:
    def __init__(self, *, llm_client=None) -> None:
        self.llm_client = llm_client or get_llm_client()

    def _assistant_for(self, conversation: Conversation, user_message: Message):
        return (
            Message.objects.filter(
                conversation=conversation,
                role=Message.Role.ASSISTANT,
                metadata__reply_to=user_message.id,
            )
            .order_by("-created_at", "-id")
            .first()
        )

    def _failed(self, assistant: Message, *, code: str, message: str, details=None) -> AppError:
        assistant.status = Message.Status.FAILED
        assistant.error_code = code
        assistant.save(update_fields=["status", "error_code", "updated_at"])
        data = {
            "conversation_id": assistant.conversation_id,
            "user_message_id": assistant.metadata.get("reply_to"),
            "assistant_message_id": assistant.id,
            "retryable": bool(getattr(details, "retryable", False)) if details else False,
        }
        if isinstance(details, dict):
            data.update(details)
        return AppError(code=code, message=message, status=_status_for(code), details=data)

    def send_message(
        self,
        *,
        user,
        conversation: Conversation,
        content: str,
        client_message_id=None,
    ) -> ChatResult:
        if conversation.user_id != user.id:
            raise AppError(
                code=error_codes.CONVERSATION_NOT_FOUND,
                message="会话不存在",
                status=404,
            )
        content = (content or "").strip()
        if not content:
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="消息内容不能为空",
                status=400,
            )
        if len(content) > 4000:
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="消息内容不能超过 4000 字符",
                status=400,
            )

        if client_message_id:
            existing = Message.objects.filter(
                conversation=conversation,
                role=Message.Role.USER,
                client_message_id=client_message_id,
            ).first()
            if existing:
                assistant = self._assistant_for(conversation, existing)
                return ChatResult(existing, assistant, conversation, created=False)

        try:
            with transaction.atomic():
                user_message = Message.objects.create(
                    conversation=conversation,
                    user=user,
                    role=Message.Role.USER,
                    content=content,
                    status=Message.Status.COMPLETED,
                    client_message_id=client_message_id,
                )
                assistant = Message.objects.create(
                    conversation=conversation,
                    user=user,
                    role=Message.Role.ASSISTANT,
                    content="",
                    status=Message.Status.PENDING,
                    model=settings.DEEPSEEK_MODEL,
                    metadata={"reply_to": user_message.id},
                )
                conversation.last_message_at = timezone.now()
                if conversation.title in ("", "新对话"):
                    conversation.title = content[:30]
                conversation.save(update_fields=["last_message_at", "title", "updated_at"])
        except IntegrityError:
            existing = Message.objects.filter(
                conversation=conversation,
                role=Message.Role.USER,
                client_message_id=client_message_id,
            ).first()
            if existing is None:
                raise
            assistant = self._assistant_for(conversation, existing)
            return ChatResult(existing, assistant, conversation, created=False)

        try:
            context = build_context(
                user=user,
                conversation=conversation,
                current_message=user_message,
            )
        except LLMContextError as exc:
            raise self._failed(
                assistant,
                code=exc.code,
                message=exc.message,
                details=exc.details,
            ) from exc
        except Exception as exc:  # noqa: BLE001
            logger.warning("chat_context_failed: %s", exc.__class__.__name__)
            raise self._failed(
                assistant,
                code=error_codes.INTERNAL_ERROR,
                message="对话上下文构建失败",
            ) from exc

        try:
            response = self.llm_client.chat(
                context.messages,
                temperature=settings.AI_TEMPERATURE,
                max_tokens=settings.AI_MAX_TOKENS,
            )
        except LLMError as exc:
            raise self._failed(
                assistant,
                code=exc.code,
                message=exc.message,
                details=exc,
            ) from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("chat_llm_unexpected")
            raise self._failed(
                assistant,
                code=error_codes.INTERNAL_ERROR,
                message="AI 服务异常",
            ) from exc

        assistant.content = response.content
        assistant.status = Message.Status.COMPLETED
        assistant.model = response.model
        assistant.prompt_tokens = response.prompt_tokens
        assistant.completion_tokens = response.completion_tokens
        assistant.total_tokens = response.total_tokens
        assistant.metadata = {
            **(assistant.metadata or {}),
            "prompt_version": context.prompt_version,
            "memory_entry_ids": context.memory_entry_ids,
            "profile_version": context.profile_version,
        }
        assistant.save(
            update_fields=[
                "content",
                "status",
                "model",
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "metadata",
                "updated_at",
            ]
        )
        conversation.last_message_at = timezone.now()
        conversation.save(update_fields=["last_message_at", "updated_at"])

        # Enqueue only; a separate worker owns the second LLM call.
        try:
            if settings.AI_MEMORY_EXTRACTION_ENABLED and get_mode(user) == "normal":
                enqueue_extraction_job(user, user_message)
        except Exception as exc:  # noqa: BLE001 - chat success must not be lost
            logger.exception("memory_extraction_enqueue_failed")

        return ChatResult(user_message, assistant, conversation, created=True)


def _status_for(code: str) -> int:
    return {
        error_codes.AI_CONFIGURATION_ERROR: 503,
        error_codes.AI_TIMEOUT: 504,
        error_codes.AI_UPSTREAM_ERROR: 502,
        error_codes.AI_UPSTREAM_RATE_LIMITED: 429,
        error_codes.AI_EMPTY_RESPONSE: 422,
        error_codes.AI_OUTPUT_INVALID: 422,
        error_codes.AI_CONTEXT_TOO_LARGE: 400,
    }.get(code, 500)
