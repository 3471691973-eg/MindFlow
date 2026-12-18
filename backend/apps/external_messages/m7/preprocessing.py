"""G1 message normalization, filtering and lightweight pre-screening.

Raw messages are never modified or deleted. Filtered messages only get their
``ai_status``/``filter_reason`` updated for audit purposes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from django.utils import timezone

from ..models import ConversationContext, ExternalMessage

_HIGH_KEYWORDS = (
    "截止",
    "deadline",
    "之前",
    "必须",
    "需要",
    "安排",
    "决定",
    "紧急",
    "尽快",
    "今天",
    "明天",
    "后天",
    "下周",
    "周五",
    "会议",
    "评审",
    "提交",
    "发布",
    "上线",
    "取消",
    "更改",
    "延期",
    "风险",
    "问题",
    "故障",
    "负责",
    "完成",
    "进度",
    "通知",
    "要求",
    "请",
    "todo",
    "asap",
)
_MEDIUM_KEYWORDS = (
    "进度",
    "完成",
    "联调",
    "测试",
    "文档",
    "接口",
    "设计",
    "需求",
    "讨论",
    "方案",
    "计划",
    "确认",
)
_LOW_ONLY_PATTERNS = (
    r"^(嗯+|哦+|好+的?|ok|okay|收到|谢谢|感谢|哈哈+|呵呵|在吗|在不在|1|\+1|👍|🙏|\[.*\])[!！。.,，~～]*$",
)
_SYSTEM_NOISE_PATTERNS = (
    r"^(对方已撤回|撤回了一条消息|以下为新消息|\[系统消息\]|你已添加了|拍了拍)",
    r"^这是一条系统消息",
    r"^加入群聊$",
    r"^退出了群聊$",
)
_MENTION_RE = re.compile(r"@[\w一-鿿-]+")


@dataclass
class ImportanceResult:
    level: str  # high / normal / low
    score: int
    reasons: list[str] = field(default_factory=list)


@dataclass
class PreparedMessage:
    message: ExternalMessage
    importance: str
    reasons: list[str]
    is_target: bool = True


def conversation_key(message: ExternalMessage) -> str:
    """Stable per-conversation key within a source; messages without an ID get
    a per-source pseudo conversation so different sources never mix."""
    if message.conversation_id:
        return message.conversation_id[:255]
    return f"__none__:{message.source_id}"


def _looks_like_low_only(content: str) -> bool:
    text = content.strip()
    if not text:
        return True
    if len(text) <= 3 and not any(ch.isdigit() for ch in text):
        return True
    return any(re.match(pattern, text, re.IGNORECASE) for pattern in _LOW_ONLY_PATTERNS)


def classify_importance(message: ExternalMessage) -> ImportanceResult:
    """Rule-based priority pre-screen. Never drops normal context by itself."""
    content = (message.content or "").strip()
    lowered = content.lower()
    if message.content_type != ExternalMessage.ContentType.TEXT:
        return ImportanceResult("normal", 40, ["non_text"])

    high_hits = [kw for kw in _HIGH_KEYWORDS if kw in lowered]
    if _MENTION_RE.search(content):
        high_hits.append("mention")
    if re.search(r"\d{1,2}[:：]\d{2}|\d{1,2}月\d{1,2}日|\d{4}-\d{1,2}-\d{1,2}", content):
        high_hits.append("date_or_time")

    if _looks_like_low_only(content):
        return ImportanceResult("low", 5, ["chitchat_or_noise"])

    if high_hits:
        score = min(100, 60 + 8 * len(high_hits))
        return ImportanceResult("high", score, high_hits[:5])

    medium_hits = [kw for kw in _MEDIUM_KEYWORDS if kw in lowered]
    if medium_hits:
        return ImportanceResult("normal", 45 + 5 * len(medium_hits), medium_hits[:5])

    return ImportanceResult("normal", 30, ["general"])


def is_system_noise(message: ExternalMessage) -> bool:
    content = (message.content or "").strip()
    if not content:
        return True
    if message.content_type == ExternalMessage.ContentType.UNSUPPORTED:
        return True
    if message.is_recalled:
        return True
    for pattern in _SYSTEM_NOISE_PATTERNS:
        if re.match(pattern, content):
            return True
    return False


def filter_reason(message: ExternalMessage, context: ConversationContext | None) -> str | None:
    """Return the skip reason, or None when the message should be analyzed."""
    if message.deleted_at is not None:
        return "deleted"
    if message.is_recalled or message.metadata.get("content_status") == "recalled":
        return "recalled"
    if context is not None and not context.analysis_enabled:
        return "conversation_excluded"
    if not (message.content or "").strip():
        return "empty"
    if message.content_type == ExternalMessage.ContentType.UNSUPPORTED:
        return "unsupported_type"
    if is_system_noise(message):
        return "system_noise"
    return None


def mark_skipped(message: ExternalMessage, reason: str) -> None:
    message.ai_status = ExternalMessage.AIStatus.SKIPPED
    message.ai_processed_at = timezone.now()
    message.filter_reason = reason[:50]
    message.save(update_fields=["ai_status", "ai_processed_at", "filter_reason", "updated_at"])


def mark_processed(message: ExternalMessage) -> None:
    message.ai_status = ExternalMessage.AIStatus.PROCESSED
    message.ai_processed_at = timezone.now()
    message.filter_reason = None
    message.save(update_fields=["ai_status", "ai_processed_at", "filter_reason", "updated_at"])


def mark_failed(message: ExternalMessage) -> None:
    message.ai_status = ExternalMessage.AIStatus.FAILED
    message.save(update_fields=["ai_status", "updated_at"])


def prepare_pending_messages(
    context: ConversationContext,
    messages: list[ExternalMessage],
    *,
    dedupe: bool = True,
) -> tuple[list[PreparedMessage], dict[str, int]]:
    """Filter a batch of user-scoped messages and compute importance.

    Returns prepared messages (including low-priority context, flagged) and
    counters for audit.
    """
    counts: dict[str, int] = {}
    prepared: list[PreparedMessage] = []
    seen_hashes: set[str] = set()
    seen_contents: set[tuple[str, str]] = set()
    for message in messages:
        reason = filter_reason(message, context)
        if reason:
            mark_skipped(message, reason)
            counts[reason] = counts.get(reason, 0) + 1
            continue
        if dedupe:
            content_key = (
                (message.sender_name or "").strip(),
                (message.content or "").strip(),
            )
            if message.dedup_hash in seen_hashes or content_key in seen_contents:
                mark_skipped(message, "duplicate")
                counts["duplicate"] = counts.get("duplicate", 0) + 1
                continue
            seen_hashes.add(message.dedup_hash)
            seen_contents.add(content_key)
        importance = classify_importance(message)
        prepared.append(
            PreparedMessage(
                message=message,
                importance=importance.level,
                reasons=importance.reasons,
            )
        )
    return prepared, counts
