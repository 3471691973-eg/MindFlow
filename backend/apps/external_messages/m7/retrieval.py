"""G2 hybrid retrieval: historical messages, projects, tasks and memories.

All queries are strictly scoped to the current user. Long-term memory uses
the existing memory hybrid retrieval (PostgreSQL keywords + optional BGE /
Qdrant vectors); message/project/task retrieval uses PostgreSQL keyword
scoring and degrades cleanly if the vector stack is unavailable.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apps.memory.models import MemoryEntry
from apps.memory.utils import query_terms
from apps.projects.models import Project
from apps.tasks.models import Task

from ..models import ExternalMessage, TaskCandidate

logger = logging.getLogger(__name__)

_STOP_TERMS = {
    "那个", "这个", "什么", "时候", "怎么", "怎样", "是否", "可以", "一下",
    "我们", "你们", "他们", "已经", "还是", "就是", "然后", "但是", "因为",
    "所以", "如果", "没有", "不是", "一个", "那个", "这些", "那些", "的话",
    "请问", "帮忙", "麻烦", "谢谢", "好的", "收到",
}
_MIN_RELEVANCE = 0.20

# Lightweight, auditable query expansion for common Chinese workplace terms.
# Not a general semantic model; message-level vector recall remains a separate
# decision (see M7.2 retrieval evaluation).
_SYNONYM_GROUPS = [
    {"支付", "付款", "收款", "转账", "账单"},
    {"异常", "报错", "错误", "失败", "故障", "bug"},
    {"回调", "通知", "提醒", "webhook"},
    {"截止", "期限", "到期", "ddl"},
    {"会议", "开会", "例会", "评审会"},
    {"评审", "review", "验收", "审核"},
    {"接口", "api", "服务端"},
    {"文档", "说明文档", "材料", "资料"},
    {"上线", "发布", "部署", "发版"},
    {"周报", "工作周报", "日报", "汇报"},
    {"任务", "待办", "事项", "行动项"},
    {"联调", "对接", "集成测试", "集成"},
    {"整理", "梳理", "汇总", "总结"},
    {"确认", "确定", "敲定", "商定"},
    {"进度", "进展", "状态", "情况"},
]
_SYNONYM_MAP: dict[str, set[str]] = {}
for _group in _SYNONYM_GROUPS:
    for _term in _group:
        _SYNONYM_MAP.setdefault(_term, set()).update(_group - {_term})


@dataclass
class RetrievedEvidence:
    messages: list[dict] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    memories: list[MemoryEntry] = field(default_factory=list)
    vector_degraded: bool = False
    counts: dict = field(default_factory=dict)


def _base_terms(text: str) -> set[str]:
    return {
        term
        for term in query_terms(text or "")
        if term.strip() and term.strip() not in _STOP_TERMS
    }


def _expand_terms(base: set[str]) -> set[str]:
    if not getattr(settings, "M7_RETRIEVAL_SYNONYMS_ENABLED", True):
        return set(base)
    expanded = set(base)
    for term in base:
        expanded.update(_SYNONYM_MAP.get(term, set()))
    return expanded


def _terms(text: str, *, expand: bool = True) -> set[str]:
    base = _base_terms(text)
    return _expand_terms(base) if expand else base


def _score_with_terms(
    query: str,
    query_terms_set: set[str],
    base_count: int,
    *texts: str,
    boost_texts: tuple[str, ...] | None = None,
) -> float:
    if not query_terms_set or base_count <= 0:
        return 0.0
    haystack = _base_terms(" ".join(t or "" for t in texts))
    if not haystack:
        return 0.0
    overlap = len(query_terms_set & haystack)
    score = min(1.0, overlap / max(1, base_count))
    lowered_query = (query or "").strip().lower()
    for text in (boost_texts if boost_texts is not None else texts):
        value = (text or "").strip().lower()
        if not value:
            continue
        if value in lowered_query:
            score = max(score, 0.9)
        if lowered_query and lowered_query in value:
            score = max(score, 1.0)
    if score > 0 and score < _MIN_RELEVANCE:
        return 0.0
    return round(min(1.0, score), 4)


def score_text(query: str, *texts: str) -> float:
    base = _base_terms(query)
    terms = _expand_terms(base)
    return _score_with_terms(query, terms, len(base), *texts)


def search_messages(
    user,
    query: str,
    *,
    conversation_id: str | None = None,
    since: datetime | None = None,
    before: datetime | None = None,
    project_id: int | None = None,
    exclude_ids: set[int] | None = None,
    limit: int | None = None,
    extra_terms: set[str] | None = None,
) -> list[dict]:
    limit = limit or settings.M7_RETRIEVAL_MESSAGE_LIMIT
    queryset = ExternalMessage.objects.select_related("source").filter(
        user=user, deleted_at__isnull=True, is_recalled=False
    )
    if conversation_id:
        queryset = queryset.filter(conversation_id=conversation_id)
    if since:
        queryset = queryset.filter(Q(sent_at__gte=since) | Q(sent_at__isnull=True, received_at__gte=since))
    if before:
        queryset = queryset.filter(Q(sent_at__lt=before) | Q(sent_at__isnull=True, received_at__lt=before))
    if project_id:
        conversation_ids = set(
            TaskCandidate.objects.filter(
                user=user, project_id=project_id
            ).values_list("conversation_id", flat=True)
        )
        conversation_ids.update(
            user.ai_insights.filter(project_id=project_id).values_list(
                "conversation_id", flat=True
            )
        )
        conversation_ids.discard("")
        if not conversation_ids:
            return []
        queryset = queryset.filter(conversation_id__in=conversation_ids)
    if exclude_ids:
        queryset = queryset.exclude(id__in=exclude_ids)

    candidates = list(
        queryset.order_by("-sent_at", "-received_at", "-id")[:400]
    )
    now = timezone.now()
    query_base = _base_terms(query)
    query_terms_set = _expand_terms(query_base)
    if extra_terms:
        query_terms_set.update(term for term in extra_terms if term)
    scored: list[tuple[float, ExternalMessage]] = []
    for message in candidates:
        relevance = _score_with_terms(
            query,
            query_terms_set,
            len(query_base),
            message.content or "",
            message.conversation_title or "",
            message.sender_name or "",
            boost_texts=(message.content or "", message.conversation_title or ""),
        )
        if relevance < _MIN_RELEVANCE:
            continue
        message_time = message.sent_at or message.received_at
        age_days = max(0.0, (now - message_time).total_seconds() / 86400)
        recency = max(0.0, 1.0 - age_days / 180.0)
        score = relevance * 0.8 + recency * 0.2
        scored.append((score, message))
    scored.sort(key=lambda item: (-item[0], -item[1].id))
    results = []
    for score, message in scored[:limit]:
        message_time = message.sent_at or message.received_at
        results.append(
            {
                "id": message.id,
                "external_id": message.external_id,
                "source": message.source.kind,
                "conversation_id": message.conversation_id,
                "conversation_title": message.conversation_title,
                "sender_id": message.sender_id,
                "sender_name": message.sender_name,
                "content": (message.content or "")[: settings.M7_ANALYSIS_MAX_MESSAGE_CHARS],
                "sent_at": message_time.isoformat(),
                "received_at": message.received_at.isoformat(),
                "score": round(score, 4),
            }
        )
    return results


def search_projects(user, query: str, *, limit: int = 5) -> list[tuple[Project, float]]:
    projects = list(
        Project.objects.filter(user=user, deleted_at__isnull=True).exclude(
            status=Project.Status.ARCHIVED
        )[:100]
    )
    scored = []
    for project in projects:
        score = score_text(
            query,
            project.name,
            project.description,
            project.goals,
            " ".join(project.keywords or []),
        )
        if score > 0:
            scored.append((project, score))
    scored.sort(key=lambda item: (-item[1], -item[0].updated_at.timestamp()))
    return scored[:limit]


def search_tasks(user, query: str, *, project_id: int | None = None, limit: int = 8) -> list[tuple[Task, float]]:
    queryset = Task.objects.filter(user=user, deleted_at__isnull=True).exclude(
        status__in=[Task.Status.DONE, Task.Status.CANCELLED]
    )
    if project_id:
        queryset = queryset.filter(project_id=project_id)
    matched = []
    recent = []
    for task in queryset.order_by("-updated_at", "-id")[:200]:
        score = score_text(query, task.title, task.description)
        if score > 0:
            matched.append((task, score))
        elif len(recent) < 5:
            recent.append((task, 0.0))
    matched.sort(key=lambda item: (-item[1], -item[0].updated_at.timestamp()))
    if len(matched) >= limit:
        return matched[:limit]
    # Always give the model a small view of recent open tasks so it can detect
    # updates/completions/cancellations even when wording differs.
    return matched + recent[: max(0, limit - len(matched))]


def retrieve_evidence(
    user,
    query: str,
    *,
    conversation_id: str | None = None,
    since: datetime | None = None,
    before: datetime | None = None,
    project_id: int | None = None,
    exclude_message_ids: set[int] | None = None,
    include_memory: bool = True,
) -> RetrievedEvidence:
    result = RetrievedEvidence()
    query = (query or "").strip()
    if not query:
        return result
    project_matches = search_projects(user, query)
    result.projects = [p for p, _ in project_matches]
    extra_terms: set[str] = set()
    if project_matches and getattr(settings, "M7_RETRIEVAL_PROJECT_ALIAS_ENABLED", True):
        for project, _score in project_matches[:3]:
            alias_text = project.name + " " + " ".join(project.keywords or [])
            extra_terms.update(_base_terms(alias_text))
    result.messages = search_messages(
        user,
        query,
        conversation_id=conversation_id,
        since=since,
        before=before,
        project_id=project_id,
        exclude_ids=exclude_message_ids,
        extra_terms=extra_terms,
    )
    result.tasks = [t for t, _ in search_tasks(user, query, project_id=project_id)]
    if include_memory and settings.M7_MEMORY_LINK_ENABLED:
        try:
            from apps.memory.services.retrieval import retrieve as retrieve_memories

            result.memories = list(
                retrieve_memories(user, query, limit=settings.M7_RETRIEVAL_LIMIT)
            )
        except Exception as exc:  # noqa: BLE001 - memory is optional context
            logger.warning("m7_memory_retrieval_failed: %s", exc.__class__.__name__)
            result.vector_degraded = True
            result.memories = []
    result.counts = {
        "messages": len(result.messages),
        "projects": len(result.projects),
        "tasks": len(result.tasks),
        "memories": len(result.memories),
    }
    return result


__all__ = [
    "RetrievedEvidence",
    "retrieve_evidence",
    "search_messages",
    "search_projects",
    "search_tasks",
    "score_text",
]
