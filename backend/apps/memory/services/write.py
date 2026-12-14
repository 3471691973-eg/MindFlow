from __future__ import annotations

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.memory.models import MemoryCandidate, MemoryEntry, MemoryNeverMention
from apps.memory.sensitive import refusal
from apps.memory.services import settings as memory_settings
from apps.memory.services.audit import log_action
from apps.memory.services.matching import normalize_for_match
from apps.memory.services.summary import active_entries, rebuild_profile
from apps.memory.utils import extract_keywords, jaccard, normalize_text, text_hash


def _validate_category(category: str) -> str:
    valid = set(MemoryEntry.Category.values)
    if category not in valid:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="无效的记忆分类",
            status=400,
            details={"category": [f"只能是：{', '.join(sorted(valid))}"]},
        )
    return category


def _validate_importance(value: int) -> int:
    if not isinstance(value, int) or not 1 <= value <= 10:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="importance 必须是 1-10 的整数",
            status=400,
        )
    return value


def _normalize_keywords(keywords, text: str, category: str) -> list[str]:
    cleaned = []
    for keyword in keywords or []:
        value = str(keyword).strip()
        if value and value not in cleaned:
            cleaned.append(value[:50])
    if not 2 <= len(cleaned) <= 5:
        cleaned = extract_keywords(text, category=category, limit=5)
    if not 2 <= len(cleaned) <= 5:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="keywords 需要 2-5 个",
            status=400,
        )
    return cleaned


def _validate_text(text: str) -> str:
    normalized = normalize_text(text)
    if not normalized:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="记忆内容不能为空",
            status=400,
        )
    if len(normalized) > settings.MEMORY_MAX_TEXT_CHARS:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message=f"记忆内容不能超过 {settings.MEMORY_MAX_TEXT_CHARS} 个字符",
            status=400,
            details={"text": [f"当前 {len(normalized)} 字符"]},
        )
    return normalized


def _ensure_safe(text: str, evidence: str) -> None:
    reason = refusal(f"{text}\n{evidence}")
    if reason:
        raise AppError(
            code=error_codes.MEMORY_SENSITIVE_REJECTED,
            message=reason,
            status=422,
        )


def _find_near_duplicate(
    user,
    *,
    category: str,
    text: str,
    keywords: list[str],
    exclude_id: int | None = None,
):
    threshold = settings.MEMORY_NEAR_DUPLICATE_THRESHOLD
    candidate_terms = set(keywords) | set(extract_keywords(text, category=category, limit=20))
    for entry in active_entries(user).exclude(pk=exclude_id):
        if entry.category != category:
            continue
        entry_terms = set(entry.keywords) | set(
            extract_keywords(entry.text, category=entry.category, limit=20)
        )
        if jaccard(candidate_terms, entry_terms) >= threshold:
            return entry
    return None


def _mark_vector(entry) -> None:
    """Record a vector outbox row inside the caller's transaction."""
    from apps.memory.services.vector import mark_entry_dirty

    mark_entry_dirty(entry)


def create_entry(
    user,
    *,
    text: str,
    category: str,
    keywords=None,
    importance: int = 5,
    confidence: float = 1.0,
    source_type: str = MemoryEntry.SourceType.USER_STATED,
    source_conversation=None,
    source_message=None,
    evidence: str = "",
    never_mention: bool = False,
    expires_at=None,
    metadata: dict | None = None,
    enforce_capacity: bool = True,
):
    memory_settings.ensure_write_allowed(user)
    category = _validate_category(category)
    importance = _validate_importance(importance)
    confidence = min(1.0, max(0.0, float(confidence)))
    normalized = _validate_text(text)
    evidence = normalize_text(evidence)[:60]
    _ensure_safe(normalized, evidence)
    normalized_keywords = _normalize_keywords(keywords, normalized, category)
    content_hash = text_hash(normalized)

    if source_conversation is not None and source_conversation.user_id != user.id:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="来源会话不属于当前用户", status=400)
    if source_message is not None and source_message.user_id != user.id:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="来源消息不属于当前用户", status=400)

    existing = MemoryEntry.objects.filter(
        user=user,
        content_hash=content_hash,
        status=MemoryEntry.Status.ACTIVE,
        deleted_at__isnull=True,
    ).first()
    if existing:
        return existing, False

    duplicate = _find_near_duplicate(
        user,
        category=category,
        text=normalized,
        keywords=normalized_keywords,
    )
    if duplicate:
        raise AppError(
            code=error_codes.MEMORY_DUPLICATE,
            message="已存在语义相近的记忆，请修改原记忆而不是重复添加",
            status=409,
            details={"existing_entry_id": duplicate.id},
        )

    capacity_limit = memory_settings.effective(user).max_active_entries
    active_count = active_entries(user).count()
    if enforce_capacity and active_count >= capacity_limit:
        raise AppError(
            code=error_codes.MEMORY_LIMIT_REACHED,
            message="有效记忆数量已达上限，请先合并、归档或清理",
            status=409,
            details={
                "active_entries": active_count,
                "limit": capacity_limit,
            },
        )

    with transaction.atomic():
        entry = MemoryEntry.objects.create(
            user=user,
            category=category,
            text=normalized,
            keywords=normalized_keywords,
            importance=importance,
            confidence=confidence,
            status=MemoryEntry.Status.ACTIVE,
            source_type=source_type,
            source_conversation=source_conversation,
            source_message=source_message,
            evidence=evidence,
            never_mention=never_mention,
            expires_at=expires_at,
            content_hash=content_hash,
            metadata=metadata or {},
        )
        log_action(
            user=user,
            action="entry_created",
            target_type="memory_entry",
            target_id=entry.id,
            details={"category": category, "hash": content_hash},
        )
        _mark_vector(entry)
        rebuild_profile(user, reason="entry_created")
    return entry, True


def update_entry(user, entry: MemoryEntry, **fields) -> MemoryEntry:
    memory_settings.ensure_write_allowed(user)
    if entry.user_id != user.id:
        raise AppError(code=error_codes.MEMORY_NOT_FOUND, message="记忆不存在", status=404)

    allowed = {
        "text",
        "category",
        "keywords",
        "importance",
        "status",
        "never_mention",
        "expires_at",
        "evidence",
    }
    unknown = set(fields) - allowed
    if unknown:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="包含不允许修改的字段",
            status=400,
            details={"fields": sorted(unknown)},
        )

    if "category" in fields:
        fields["category"] = _validate_category(fields["category"])
    if "importance" in fields:
        fields["importance"] = _validate_importance(fields["importance"])
    if "text" in fields:
        fields["text"] = _validate_text(fields["text"])
    if "evidence" in fields:
        fields["evidence"] = normalize_text(fields["evidence"])[:60]
    if "status" in fields:
        valid_status = set(MemoryEntry.Status.values)
        if fields["status"] not in valid_status:
            raise AppError(code=error_codes.VALIDATION_ERROR, message="无效的记忆状态", status=400)
    if "keywords" in fields:
        fields["keywords"] = _normalize_keywords(
            fields["keywords"],
            fields.get("text", entry.text),
            fields.get("category", entry.category),
        )
    elif "text" in fields:
        fields["keywords"] = _normalize_keywords(
            None,
            fields["text"],
            fields.get("category", entry.category),
        )

    next_text = fields.get("text", entry.text)
    next_evidence = fields.get("evidence", entry.evidence)
    _ensure_safe(next_text, next_evidence)

    if "text" in fields:
        new_hash = text_hash(fields["text"])
        duplicate = MemoryEntry.objects.filter(
            user=user,
            content_hash=new_hash,
            status=MemoryEntry.Status.ACTIVE,
            deleted_at__isnull=True,
        ).exclude(pk=entry.pk).first()
        if duplicate:
            raise AppError(
                code=error_codes.MEMORY_DUPLICATE,
                message="修改后的内容与已有记忆重复",
                status=409,
                details={"existing_entry_id": duplicate.id},
            )
        near = _find_near_duplicate(
            user,
            category=fields.get("category", entry.category),
            text=fields["text"],
            keywords=fields.get("keywords", entry.keywords),
            exclude_id=entry.pk,
        )
        if near:
            raise AppError(
                code=error_codes.MEMORY_DUPLICATE,
                message="修改后的内容与已有记忆语义相近",
                status=409,
                details={"existing_entry_id": near.id},
            )
        fields["content_hash"] = new_hash

    next_status = fields.get("status", entry.status)
    target_hash = fields.get("content_hash", entry.content_hash)
    if next_status == MemoryEntry.Status.ACTIVE:
        duplicate = MemoryEntry.objects.filter(
            user=user,
            content_hash=target_hash,
            status=MemoryEntry.Status.ACTIVE,
            deleted_at__isnull=True,
        ).exclude(pk=entry.pk).first()
        if duplicate:
            raise AppError(
                code=error_codes.MEMORY_DUPLICATE,
                message="恢复 active 时发现相同内容的有效记忆",
                status=409,
                details={"existing_entry_id": duplicate.id},
            )

    for key, value in fields.items():
        setattr(entry, key, value)
    try:
        with transaction.atomic():
            entry.save()
            _mark_vector(entry)
    except IntegrityError as exc:
        raise AppError(
            code=error_codes.MEMORY_DUPLICATE,
            message="记忆状态或内容与已有 active 记忆冲突",
            status=409,
        ) from exc
    log_action(
        user=user,
        action="entry_updated",
        target_type="memory_entry",
        target_id=entry.id,
        details={"fields": sorted(fields), "status": entry.status},
    )
    rebuild_profile(user, reason="entry_updated")
    return entry


def archive_entry(user, entry: MemoryEntry) -> MemoryEntry:
    memory_settings.ensure_write_allowed(user)
    if entry.user_id != user.id:
        raise AppError(code=error_codes.MEMORY_NOT_FOUND, message="记忆不存在", status=404)
    entry.status = MemoryEntry.Status.ARCHIVED
    entry.save(update_fields=["status", "updated_at"])
    _mark_vector(entry)
    log_action(
        user=user,
        action="entry_archived",
        target_type="memory_entry",
        target_id=entry.id,
        details={"status": entry.status},
    )
    rebuild_profile(user, reason="entry_archived")
    return entry


def set_never_mention(user, entry: MemoryEntry, value: bool = True) -> MemoryEntry:
    memory_settings.ensure_write_allowed(user)
    if entry.user_id != user.id:
        raise AppError(code=error_codes.MEMORY_NOT_FOUND, message="记忆不存在", status=404)
    entry.never_mention = bool(value)
    entry.save(update_fields=["never_mention", "updated_at"])
    log_action(
        user=user,
        action="entry_never_mention_set" if value else "entry_never_mention_unset",
        target_type="memory_entry",
        target_id=entry.id,
    )
    rebuild_profile(user, reason="never_mention")
    return entry


def create_never_mention_topic(user, topic: str, *, source_entry: MemoryEntry | None = None):
    memory_settings.ensure_write_allowed(user)
    normalized = normalize_text(topic)
    if len(normalized) < 2 or len(normalized) > 120:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="主题需要 2-120 个字符",
            status=400,
        )
    _ensure_safe(normalized, "")
    topic_hash = text_hash(normalize_for_match(normalized))
    obj, created = MemoryNeverMention.objects.get_or_create(
        user=user,
        topic_hash=topic_hash,
        defaults={"topic": normalized, "source_entry": source_entry},
    )
    if created:
        log_action(
            user=user,
            action="never_mention_created",
            target_type="memory_never_mention",
            target_id=obj.id,
        )
        rebuild_profile(user, reason="never_mention_topic_created")
    return obj, created


def allow_mention_topic(user, topic: str) -> int:
    """Remove a topic-level never_mention constraint; idempotent."""
    memory_settings.ensure_write_allowed(user)
    normalized = normalize_text(topic)
    if not normalized:
        raise AppError(code=error_codes.VALIDATION_ERROR, message="主题不能为空", status=400)
    topic_hash = text_hash(normalize_for_match(normalized))
    deleted, _ = MemoryNeverMention.objects.filter(
        user=user,
        topic_hash=topic_hash,
    ).delete()
    if deleted:
        log_action(
            user=user,
            action="never_mention_removed",
            target_type="memory_never_mention",
            target_id=topic_hash,
        )
        rebuild_profile(user, reason="never_mention_topic_removed")
    return deleted


def supersede_entry(user, old: MemoryEntry, new: MemoryEntry) -> MemoryEntry:
    memory_settings.ensure_write_allowed(user)
    if old.user_id != user.id or new.user_id != user.id:
        raise AppError(code=error_codes.MEMORY_NOT_FOUND, message="记忆不存在", status=404)
    old.status = MemoryEntry.Status.SUPERSEDED
    old.superseded_by = new
    old.save(update_fields=["status", "superseded_by", "updated_at"])
    _mark_vector(old)
    log_action(
        user=user,
        action="entry_superseded",
        target_type="memory_entry",
        target_id=old.id,
        details={"superseded_by": new.id},
    )
    rebuild_profile(user, reason="entry_superseded")
    return old


def forget_turn(user, message_id: int) -> dict:
    memory_settings.ensure_write_allowed(user)
    from apps.ai.models import Message

    message = Message.objects.filter(id=message_id, user=user).first()
    if message is None:
        raise AppError(code=error_codes.MESSAGE_NOT_FOUND, message="消息不存在", status=404)

    with transaction.atomic():
        entries = MemoryEntry.objects.filter(user=user, source_message_id=message.id).exclude(
            status=MemoryEntry.Status.ARCHIVED
        )
        entry_ids = list(entries.values_list("id", flat=True))
        entries.update(status=MemoryEntry.Status.ARCHIVED, updated_at=timezone.now())
        for entry in MemoryEntry.objects.filter(id__in=entry_ids):
            _mark_vector(entry)
        candidates = MemoryCandidate.objects.filter(
            user=user,
            source_message_id=message.id,
            status=MemoryCandidate.Status.PENDING,
        )
        candidate_ids = list(candidates.values_list("id", flat=True))
        candidates.update(status=MemoryCandidate.Status.REJECTED, reviewed_at=timezone.now())
        log_action(
            user=user,
            action="forget_turn",
            target_type="message",
            target_id=message.id,
            details={"entry_ids": entry_ids, "candidate_ids": candidate_ids},
        )
        rebuild_profile(user, reason="forget_turn")
    return {"archived_entries": len(entry_ids), "rejected_candidates": len(candidate_ids)}


def soft_delete_entry(user, entry: MemoryEntry) -> MemoryEntry:
    """Logical delete: hidden everywhere but not purged. Distinct from archive."""
    memory_settings.ensure_write_allowed(user)
    if entry.user_id != user.id:
        raise AppError(code=error_codes.MEMORY_NOT_FOUND, message="记忆不存在", status=404)
    entry.deleted_at = timezone.now()
    entry.save(update_fields=["deleted_at", "updated_at"])
    _mark_vector(entry)
    log_action(
        user=user,
        action="entry_deleted",
        target_type="memory_entry",
        target_id=entry.id,
        details={"source_message_id": entry.source_message_id},
    )
    rebuild_profile(user, reason="entry_deleted")
    return entry


def expire_due_entries(user) -> int:
    """Mark expired entries; returns the number transitioned."""
    now = timezone.now()
    due = MemoryEntry.objects.filter(
        user=user,
        status=MemoryEntry.Status.ACTIVE,
        deleted_at__isnull=True,
        expires_at__lte=now,
    )
    ids = list(due.values_list("id", flat=True))
    if not ids:
        return 0
    due.update(status=MemoryEntry.Status.EXPIRED, updated_at=now)
    for entry in MemoryEntry.objects.filter(id__in=ids):
        _mark_vector(entry)
    log_action(
        user=user,
        action="entries_expired",
        target_type="memory_entry",
        target_id="",
        details={"count": len(ids)},
    )
    rebuild_profile(user, reason="entries_expired")
    return len(ids)
