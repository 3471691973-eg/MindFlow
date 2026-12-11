"""Real DeepSeek end-to-end check for automatic memory and Dreaming.

Uses the real provider from ``DEEPSEEK_API_KEY``. Costs a small amount of API
credit (about 30 short calls). Refuses to run unless the database name ends
with ``_e2e``.

Usage (from backend/):

    MEMORY_VECTOR_ENABLED=true \
    MEMORY_QDRANT_URL=http://127.0.0.1:6333 \
    MEMORY_QDRANT_COLLECTION=mindflow_e2e_memory \
    MEMORY_EMBEDDING_URL=http://127.0.0.1:8123/v1 \
    .venv/Scripts/python.exe tools/e2e_real_llm_check.py --reset
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

import django

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class TrackingLLM:
    def __init__(self):
        from apps.ai.llm import get_llm_client

        self.inner = get_llm_client()
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0

    def chat(self, messages, *, temperature=None, max_tokens=None):
        response = self.inner.chat(
            messages, temperature=temperature, max_tokens=max_tokens
        )
        self.calls += 1
        self.prompt_tokens += response.prompt_tokens or 0
        self.completion_tokens += response.completion_tokens or 0
        self.total_tokens += response.total_tokens or 0
        return response

    def summary(self) -> dict:
        return {
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--database-name", default="mindflow_e2e")
    args = parser.parse_args()

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    django.setup()
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.management import call_command

    settings.DATABASES["default"]["NAME"] = args.database_name
    if not str(args.database_name).endswith("_e2e"):
        print("REFUSING: database must end with _e2e")
        return 2

    if args.reset:
        call_command("flush", interactive=False, verbosity=0)
        try:
            from qdrant_client import QdrantClient

            QdrantClient(
                url=settings.MEMORY_QDRANT_URL,
                api_key=settings.MEMORY_QDRANT_API_KEY or None,
                timeout=10,
            ).delete_collection(settings.MEMORY_QDRANT_COLLECTION)
        except Exception:  # noqa: BLE001
            pass

    if not settings.DEEPSEEK_API_KEY:
        print("DEEPSEEK_API_KEY is empty; cannot run real model check")
        return 2

    from apps.ai.models import Conversation, Message
    from apps.memory.models import MemoryCandidate, MemoryEntry
    from apps.memory.services import dreaming
    from apps.memory.services import write as write_service
    from apps.memory.services.auto_write import ingest_from_turn
    from apps.memory.services.retrieval import retrieve
    from apps.memory.services.summary import get_profile
    from apps.memory.services.vector.sync import sync_once

    User = get_user_model()
    suffix = uuid.uuid4().hex[:8]
    alice = User.objects.create_user(
        username=f"real_a_{suffix}", email=f"ra_{suffix}@e2e.local", password="E2ePass123!"
    )
    bob = User.objects.create_user(
        username=f"real_b_{suffix}", email=f"rb_{suffix}@e2e.local", password="E2ePass123!"
    )

    def message(user, content):
        conversation = Conversation.objects.create(user=user, title="real-e2e", model="deepseek")
        return Message.objects.create(
            conversation=conversation,
            user=user,
            role=Message.Role.USER,
            content=content,
            status=Message.Status.COMPLETED,
        )

    tracker = TrackingLLM()
    turns = [
        ("我是软件工程专业的大二学生，目前正在开发 MindFlow。", "identity/project"),
        ("我长期使用 Django 和 PostgreSQL 做后端开发。", "stack"),
        ("我现在更倾向于使用 DeepSeek API，不再用 OpenAI 了。", "correction/update"),
        ("我明天要去参加一个社团活动。", "short-term"),
        ("我的同学正在开发一个 Django 项目。", "third-person"),
        ("如果我以后学 Rust，可能会用它写 CLI 工具。", "hypothetical"),
        ("我不喜欢加班。", "negation/preference"),
        ("我长期使用 Django 和 PostgreSQL。", "repeat"),
        ("其实我不用 PostgreSQL 了，最近改用了 MySQL。", "conflict/update"),
        ("以后不要再提政治话题。", "never-mention"),
    ]
    # Seed an old fact so the correction has something to supersede.
    write_service.create_entry(
        alice,
        text="用户偏好使用 OpenAI API 开发",
        category="preference",
        keywords=["openai", "api", "偏好"],
        importance=7,
    )
    write_service.create_entry(
        alice,
        text="用户长期使用 PostgreSQL 数据库",
        category="stack",
        keywords=["postgresql", "数据库", "技术栈"],
        importance=7,
    )

    per_turn = []
    for content, label in turns:
        msg = message(alice, content)
        stats = ingest_from_turn(alice, msg, llm_client=tracker)
        per_turn.append({"label": label, "content": content, "stats": stats})

    write_service.create_never_mention_topic(alice, "政治")

    sync_stats = sync_once()
    entries = list(
        MemoryEntry.objects.filter(user=alice).order_by("id")
    )
    candidates = list(MemoryCandidate.objects.filter(user=alice).order_by("id"))
    report = {
        "turns": per_turn,
        "llm": tracker.summary(),
        "sync": sync_stats,
        "entries": [
            {
                "id": e.id,
                "category": e.category,
                "text": e.text,
                "status": e.status,
                "confidence": round(e.confidence, 3),
                "superseded_by": e.superseded_by_id,
            }
            for e in entries
        ],
        "candidates": [
            {"id": c.id, "category": c.category, "text": c.text, "status": c.status}
            for c in candidates
        ],
        "profile": get_profile(alice).content,
        "semantic_hits": [
            e.id
            for e in retrieve(alice, "我最近在忙的那个私人助理软件是啥")
        ],
        "politics_hits": [e.id for e in retrieve(alice, "政治")],
    }

    # Dreaming with the real provider: 20 distinct facts.
    facts = [
        ("用户是软件工程专业的学生", "identity"),
        ("用户住在成都", "identity"),
        ("用户养了一只叫团子的猫", "preference"),
        ("用户有一个妹妹", "people"),
        ("用户使用 Django 开发后端", "stack"),
        ("用户使用 PostgreSQL 存储数据", "stack"),
        ("用户使用 Redis 做缓存", "stack"),
        ("用户使用 Docker 部署服务", "stack"),
        ("用户计划考研", "goals"),
        ("用户计划明年实习", "goals"),
        ("用户准备英语六级考试", "goals"),
        ("用户想学习 Rust 语言", "goals"),
        ("用户喜欢喝美式咖啡", "preference"),
        ("用户喜欢喝绿茶", "preference"),
        ("用户偏好结论先行的回答", "preference"),
        ("用户不喜欢加班", "preference"),
        ("用户正在开发 MindFlow 个人助手", "project"),
        ("用户维护一个技术博客", "project"),
        ("用户在做课程设计项目", "project"),
        ("用户正在学习算法", "study"),
    ]
    conversation = Conversation.objects.create(user=bob, title="dream-real", model="deepseek")
    for content, _ in facts:
        Message.objects.create(
            conversation=conversation,
            user=bob,
            role=Message.Role.USER,
            content=content,
            status=Message.Status.COMPLETED,
        )
    dream_tracker = TrackingLLM()
    run1 = dreaming.run_for_user(bob, llm_client=dream_tracker)
    bob_entries_1 = MemoryEntry.objects.filter(user=bob, status=MemoryEntry.Status.ACTIVE).count()
    run2 = dreaming.run_for_user(bob, llm_client=TrackingLLM())
    bob_entries_2 = MemoryEntry.objects.filter(user=bob, status=MemoryEntry.Status.ACTIVE).count()
    report["dreaming"] = {
        "run1": {"status": run1.status, "counts": run1.counts},
        "run2": {"status": run2.status, "counts": run2.counts},
        "active_entries": [bob_entries_1, bob_entries_2],
        "llm": dream_tracker.summary(),
        "profile": get_profile(bob).content,
    }

    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
