from __future__ import annotations

import logging
from dataclasses import dataclass, field

from django.conf import settings

from apps.ai.llm.base import LLMContextError, LLMMessage
from apps.ai.models import Message
from apps.ai.prompts import PROMPT_VERSION, build_system_prompt
from apps.memory.services.retrieval import get_never_mention_topics, retrieve
from apps.memory.services.settings import memory_off
from apps.memory.services.summary import get_profile

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PromptContext:
    messages: list[LLMMessage]
    prompt_version: str = PROMPT_VERSION
    memory_entry_ids: list[int] = field(default_factory=list)
    profile_version: int = 0


def _estimate_tokens(text: str) -> int:
    # Conservative estimate: CJK and mixed text are roughly one token per
    # character or more. Never risk overflowing the provider budget.
    return max(1, len(text))


def _select_memories(profile_content: str, memories, max_chars: int):
    """Drop entries already verbatim in the profile and enforce a char budget."""
    profile_lines = {
        " ".join(line.split())
        for line in (profile_content or "").splitlines()
        if line.strip()
    }
    selected = []
    used = 0
    seen: set[str] = set()
    for entry in memories:
        text = " ".join((entry.text or "").split())
        if not text or text in seen or text in profile_lines:
            continue
        if used + len(text) > max_chars:
            break
        selected.append(entry)
        seen.add(text)
        used += len(text)
    return selected


def build_context(
    *,
    user,
    conversation,
    current_message: Message,
) -> PromptContext:
    profile_content = ""
    memories = []
    never_topics = []
    profile_version = 0

    if not memory_off(user):
        try:
            profile = get_profile(user)
            profile_content = profile.content
            profile_version = profile.version
        except Exception as exc:  # noqa: BLE001 - memory must not break chat
            logger.warning("memory_profile_read_failed: %s", exc.__class__.__name__)
        try:
            memories = retrieve(user, current_message.content)
            memories = _select_memories(
                profile_content,
                memories,
                settings.MEMORY_CONTEXT_MAX_CHARS,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("memory_retrieval_failed: %s", exc.__class__.__name__)
            memories = []
        try:
            never_topics = get_never_mention_topics(user)
        except Exception as exc:  # noqa: BLE001
            logger.warning("memory_never_mention_read_failed: %s", exc.__class__.__name__)
            never_topics = []

    system_content = build_system_prompt(
        profile_content=profile_content,
        memories=memories,
        never_mention_topics=never_topics,
    )
    system_tokens = _estimate_tokens(system_content)

    query = (
        Message.objects.filter(
            conversation=conversation,
            id__lte=current_message.id,
            status=Message.Status.COMPLETED,
            role__in=[Message.Role.USER, Message.Role.ASSISTANT],
        )
        .order_by("-created_at", "-id")[: settings.AI_MAX_CONTEXT_MESSAGES]
    )
    history = list(reversed(list(query)))
    if not history or history[-1].id != current_message.id:
        history.append(current_message)

    budget = settings.AI_MAX_CONTEXT_TOKENS - settings.AI_MAX_TOKENS
    if budget <= 0:
        raise LLMContextError("AI 上下文预算配置无效。")

    messages: list[LLMMessage] = [LLMMessage(role="system", content=system_content)]
    total = system_tokens
    for message in history:
        total += _estimate_tokens(message.content)
    while len(history) > 1 and total > budget:
        removed = history.pop(0)
        total -= _estimate_tokens(removed.content)
    if total > budget:
        raise LLMContextError(
            "当前消息与系统提示超出上下文预算，请缩短消息或稍后重试。",
            details={"context_tokens": total, "budget": budget},
        )

    messages.extend(LLMMessage(role=message.role, content=message.content) for message in history)
    return PromptContext(
        messages=messages,
        memory_entry_ids=[entry.id for entry in memories],
        profile_version=profile_version,
    )
