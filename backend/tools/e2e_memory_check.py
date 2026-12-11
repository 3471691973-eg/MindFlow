"""Real-infrastructure end-to-end check for the MindFlow memory system.

Runs against a dedicated PostgreSQL database (name must end with ``_e2e``),
a real Qdrant server and the local embedding service. The LLM is mocked only
for the Dreaming scenario because the repository must not spend real API
credits implicitly; everything else (DB, writes, outbox, embeddings, Qdrant,
hybrid retrieval, PG re-verification, deletion, isolation) is real.

Usage (from backend/):

    MEMORY_VECTOR_ENABLED=true \
    MEMORY_QDRANT_URL=http://127.0.0.1:6333 \
    MEMORY_QDRANT_COLLECTION=mindflow_e2e_memory \
    MEMORY_EMBEDDING_URL=http://127.0.0.1:8123/v1 \
    DATABASE_URL=postgres://user:pass@127.0.0.1:5432/mindflow_e2e \
    .venv/Scripts/python.exe tools/e2e_memory_check.py --reset

Safety: refuses to run unless the database name ends with ``_e2e``.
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


def _setup() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    django.setup()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Flush the e2e DB and drop the test collection.")
    parser.add_argument("--database-name", default="mindflow_e2e")
    args = parser.parse_args()

    _setup()
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.management import call_command

    settings.DATABASES["default"]["NAME"] = args.database_name
    dbname = settings.DATABASES["default"]["NAME"]
    if not str(dbname).endswith("_e2e"):
        print(f"REFUSING: database {dbname!r} does not end with _e2e")
        return 2
    if not settings.MEMORY_VECTOR_ENABLED:
        print("MEMORY_VECTOR_ENABLED must be true for this check")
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
        except Exception:  # noqa: BLE001 - collection may not exist
            pass

    from apps.ai.llm.base import LLMResponse
    from apps.ai.models import Conversation, Message
    from apps.memory.models import MemoryCandidate, MemoryEntry
    from apps.memory.services import dreaming, operations
    from apps.memory.services import write as write_service
    from apps.memory.services.auto_write import ingest_candidates
    from apps.memory.services.retrieval import retrieve, retrieve_scored
    from apps.memory.services.summary import get_profile
    from apps.memory.services.vector.sync import sync_once

    User = get_user_model()
    suffix = uuid.uuid4().hex[:8]
    alice = User.objects.create_user(username=f"e2e_a_{suffix}", email=f"a_{suffix}@e2e.local", password="E2ePass123!")
    bob = User.objects.create_user(username=f"e2e_b_{suffix}", email=f"b_{suffix}@e2e.local", password="E2ePass123!")
    carol = User.objects.create_user(username=f"e2e_c_{suffix}", email=f"c_{suffix}@e2e.local", password="E2ePass123!")

    report: dict = {"database": dbname, "collection": settings.MEMORY_QDRANT_COLLECTION, "scenarios": {}}

    def message(user, content):
        conversation = Conversation.objects.create(user=user, title="e2e", model="fake")
        return Message.objects.create(
            conversation=conversation,
            user=user,
            role=Message.Role.USER,
            content=content,
            status=Message.Status.COMPLETED,
        )

    def cand(text, *, category="preference", evidence=None, keywords=None, basis="explicit", scope="self", relation_hint="", importance=8):
        return {
            "category": category,
            "text": text,
            "keywords": keywords or ["用户", "长期", "偏好"],
            "importance": importance,
            "evidence": evidence or text,
            "basis": basis,
            "scope": scope,
            "relation_hint": relation_hint,
            "temporal_context": "",
        }

    def ingest(user, candidates, content):
        msg = message(user, content)
        return ingest_candidates(
            user,
            candidates,
            source_conversation=msg.conversation,
            source_message=msg,
            source_content=content,
        )

    # A. First memory -------------------------------------------------------
    stats_a = ingest(
        alice,
        [
            cand("用户是软件工程专业的大二学生", category="identity", evidence="我是软件工程专业的大二学生", keywords=["软件工程", "大二", "学生"]),
            cand("用户正在开发 MindFlow 个人 AI 助手", category="project", evidence="我正在开发 MindFlow 个人 AI 助手", keywords=["mindflow", "ai", "项目"]),
        ],
        "我是软件工程专业的大二学生，目前正在开发 MindFlow。",
    )
    stats_sync = sync_once()
    entries_a = MemoryEntry.objects.filter(user=alice, status=MemoryEntry.Status.ACTIVE)
    report["scenarios"]["A_first_memory"] = {
        "stats": stats_a,
        "sync": stats_sync,
        "active_entries": entries_a.count(),
        "profile_has_mindflow": "MindFlow" in get_profile(alice).content,
    }
    assert entries_a.count() == 2
    assert "MindFlow" in get_profile(alice).content

    # B. Preference update --------------------------------------------------
    old_pref, _ = write_service.create_entry(
        alice,
        text="用户偏好使用 OpenAI API 开发",
        category="preference",
        keywords=["api", "偏好", "开发"],
        importance=7,
    )
    stats_b = ingest(
        alice,
        [cand("用户现在更倾向于使用 DeepSeek API 开发", evidence="我现在更倾向于使用 DeepSeek API 开发", keywords=["api", "偏好", "deepseek"], relation_hint="update")],
        "我现在更倾向于使用 DeepSeek API 开发。",
    )
    old_pref.refresh_from_db()
    deepseek = MemoryEntry.objects.filter(user=alice, text="用户现在更倾向于使用 DeepSeek API 开发", status=MemoryEntry.Status.ACTIVE).first()
    report["scenarios"]["B_preference_update"] = {
        "stats": stats_b,
        "old_status": old_pref.status,
        "old_superseded_by": old_pref.superseded_by_id,
        "new_entry_id": deepseek.id if deepseek else None,
    }
    assert stats_b["updated"] == 1
    assert old_pref.status == MemoryEntry.Status.SUPERSEDED
    assert old_pref.superseded_by_id == deepseek.id
    assert "OpenAI" not in get_profile(alice).content

    # C. Third person -------------------------------------------------------
    stats_c = ingest(
        alice,
        [cand("用户同学正在开发一个 Django 项目", category="project", evidence="我的同学正在开发一个 Django 项目", keywords=["同学", "django", "项目"])],
        "我的同学正在开发一个 Django 项目。",
    )
    report["scenarios"]["C_third_person"] = {
        "stats": stats_c,
        "active_matching": MemoryEntry.objects.filter(user=alice, text__contains="同学", status=MemoryEntry.Status.ACTIVE).count(),
        "pending_candidates": MemoryCandidate.objects.filter(user=alice, status=MemoryCandidate.Status.PENDING).count(),
    }
    assert stats_c["pending"] == 1
    assert MemoryEntry.objects.filter(user=alice, text__contains="同学", status=MemoryEntry.Status.ACTIVE).count() == 0

    # D. Semantic recall ----------------------------------------------------
    sync_once()
    query = "我最近在忙的那个私人助理软件是啥"
    scored = retrieve_scored(alice, query)
    mindflow = entries_a.filter(text__contains="MindFlow").first()
    report["scenarios"]["D_semantic_recall"] = {
        "query": query,
        "hit_ids": [entry.id for entry, _ in scored],
        "scores": {entry.id: round(score, 4) for entry, score in scored},
        "target_id": mindflow.id,
    }
    assert mindflow.id in {entry.id for entry, _ in scored}

    # Prove the hit is semantic, not a keyword false positive.
    settings.MEMORY_VECTOR_ENABLED = False
    keyword_only_ids = {entry.id for entry, _ in retrieve_scored(alice, query)}
    settings.MEMORY_VECTOR_ENABLED = True
    report["scenarios"]["D_semantic_recall"]["keyword_only_ids"] = sorted(keyword_only_ids)
    assert mindflow.id not in keyword_only_ids

    # E. Forget / deletion --------------------------------------------------
    sync_once()
    before_delete = retrieve(alice, "MindFlow")
    write_service.soft_delete_entry(alice, mindflow)
    # Before the vector worker runs, PostgreSQL must already hide it.
    during = retrieve(alice, "MindFlow")
    sync_once()
    after = retrieve(alice, "MindFlow")
    report["scenarios"]["E_delete"] = {
        "before": [e.id for e in before_delete],
        "during": [e.id for e in during],
        "after": [e.id for e in after],
        "profile_has_mindflow": "MindFlow" in get_profile(alice).content,
    }
    assert mindflow.id not in {e.id for e in during}
    assert mindflow.id not in {e.id for e in after}

    # F. User isolation -----------------------------------------------------
    ingest(bob, [cand("用户喜欢喝咖啡", evidence="我喜欢喝咖啡", keywords=["咖啡", "饮品", "偏好"])], "我喜欢喝咖啡。")
    sync_once()
    alice_ids = {e.id for e in retrieve(alice, "咖啡")}
    bob_ids = {e.id for e in retrieve(bob, "咖啡")}
    bob_cafe = MemoryEntry.objects.get(user=bob, text="用户喜欢喝咖啡")
    report["scenarios"]["F_isolation"] = {
        "alice_ids": sorted(alice_ids),
        "bob_ids": sorted(bob_ids),
        "bob_cafe_id": bob_cafe.id,
    }
    assert bob_cafe.id in bob_ids
    assert bob_cafe.id not in alice_ids

    # G. never_mention ------------------------------------------------------
    politics, _ = write_service.create_entry(alice, text="用户关注政治话题", category="preference", keywords=["政治", "关注", "话题"])
    sync_once()
    write_service.create_never_mention_topic(alice, "政治")
    retrieved = retrieve(alice, "政治")
    report["scenarios"]["G_never_mention"] = {
        "retrieved_ids": [e.id for e in retrieved],
        "profile_has_politics": "政治" in get_profile(alice).content,
        "politics_id": politics.id,
    }
    assert politics.id not in {e.id for e in retrieved}
    assert "政治" not in get_profile(alice).content

    # H. Dreaming (real DB/Qdrant, mocked LLM) ------------------------------
    class FakeLLM:
        def __init__(self, responses):
            self.responses = list(responses)
            self.calls = 0

        def chat(self, messages, *, temperature=None, max_tokens=None):
            self.calls += 1
            content = self.responses.pop(0) if self.responses else json.dumps({"candidates": []})
            return LLMResponse(content=content, model="e2e-fake")

    def extraction(text, category, evidence, keywords):
        return json.dumps(
            {
                "candidates": [
                    {
                        "category": category,
                        "text": text,
                        "keywords": keywords,
                        "importance": 8,
                        "evidence": evidence,
                        "basis": "explicit",
                        "scope": "self",
                        "relation_hint": "add",
                    }
                ]
            },
            ensure_ascii=False,
        )

    dream_messages = [
        "我是大二学生，专业是软件工程",
        "我一直在用 Django 和 PostgreSQL 开发",
        "我正在开发一个个人 AI 助手项目",
        "我偏好结论先行的回答方式",
        "我计划今年准备英语六级",
    ]
    for content in dream_messages:
        message(carol, content)
    responses = [
        extraction("用户是软件工程专业的大二学生", "identity", "我是大二学生，专业是软件工程", ["软件工程", "大二", "学生"]),
        extraction("用户长期使用 Django 和 PostgreSQL", "stack", "我一直在用 Django 和 PostgreSQL 开发", ["django", "postgresql", "技术栈"]),
        extraction("用户正在开发个人 AI 助手项目", "project", "我正在开发一个个人 AI 助手项目", ["ai", "助手", "项目"]),
        extraction("用户偏好结论先行的回答方式", "preference", "我偏好结论先行的回答方式", ["结论先行", "偏好", "回答"]),
        extraction("用户计划今年准备英语六级", "goals", "我计划今年准备英语六级", ["英语六级", "计划", "目标"]),
    ]
    run1 = dreaming.run_for_user(carol, llm_client=FakeLLM(responses))
    count1 = MemoryEntry.objects.filter(user=carol, status=MemoryEntry.Status.ACTIVE).count()
    run2 = dreaming.run_for_user(carol, llm_client=FakeLLM([]))
    count2 = MemoryEntry.objects.filter(user=carol, status=MemoryEntry.Status.ACTIVE).count()
    # Simulate a crash after execution but before the cursor advanced.
    from apps.memory.models import MemoryDreamingState

    MemoryDreamingState.objects.filter(user=carol).update(last_message_id=None)
    run3 = dreaming.run_for_user(carol, llm_client=FakeLLM(responses))
    count3 = MemoryEntry.objects.filter(user=carol, status=MemoryEntry.Status.ACTIVE).count()
    report["scenarios"]["H_dreaming"] = {
        "run1": {"status": run1.status, "counts": run1.counts},
        "run2": {"status": run2.status, "counts": run2.counts},
        "run3_rerun": {"status": run3.status, "counts": run3.counts},
        "active_counts": [count1, count2, count3],
    }
    assert run1.status == "succeeded"
    assert run1.counts["messages"] == 5
    assert count2 == count1
    assert count3 == count1

    # I. Operation worker on real DB ---------------------------------------
    to_archive, _ = write_service.create_entry(bob, text="用户喜欢喝茶", category="preference", keywords=["茶", "饮品", "偏好"])
    op, _ = operations.enqueue(
        user=bob,
        operation_type=operations.MemoryOperation.OpType.ARCHIVE,
        payload={"entry_id": to_archive.id},
        idempotency_key=f"e2e-archive-{suffix}",
    )
    worker_stats = operations.process_pending_operations()
    to_archive.refresh_from_db()
    report["scenarios"]["I_operation_worker"] = {
        "worker": worker_stats,
        "status": to_archive.status,
    }
    assert to_archive.status == MemoryEntry.Status.ARCHIVED

    report["ok"] = True
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
