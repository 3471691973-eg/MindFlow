"""Fixed-corpus retrieval quality benchmark (M7.2 expanded).

Compares baseline keyword retrieval (synonym/project-alias expansion off) with
the enhanced deterministic retrieval on the SAME corpus and queries. Reports
Recall/Precision@3 and @5, evidence coverage, irrelevant hits and latency.
No external embedding service is required; labels are synthetic.
"""

from __future__ import annotations

import json
import time

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone

from apps.external_messages.models import ExternalMessage, MessageSource
from apps.external_messages.m7.retrieval import retrieve_evidence
from apps.projects.models import Project


CORPUS = [
    ("exact", "c1", "张三", "退款接口兼容性需要补充测试用例"),
    ("exact_noise", "c1", "李四", "今天下午一起吃饭吧"),
    ("synonym", "c2", "张三", "支付回调异常导致订单状态不同步"),
    ("synonym_noise", "c2", "李四", "周末去爬山"),
    ("pronoun", "c3", "张三", "项目初版提交截止时间是周三下午三点"),
    ("pronoun_ctx", "c3", "李四", "那个初版什么时候要交？"),
    ("project_old", "c4", "张三", "APay 退款需求已经确认"),
    ("project_noise", "c4", "李四", "另一个项目先暂停"),
    ("abbrev", "c5", "张三", "API 接口兼容性评估需要补充"),
    ("abbrev_noise", "c5", "李四", "中午吃什么"),
    ("person_old", "c6", "张三", "登录接口周四可以完成"),
    ("person_noise", "c6", "李四", "张三今天请假"),
    ("time_old", "c7", "张三", "周五之前提交评审材料给老师"),
    ("time_noise", "c7", "李四", "评审会议室在三楼"),
    ("status_old", "c8", "张三", "后端接口联调已经完成，前端还没开始"),
    ("status_noise", "c8", "李四", "晚上吃什么"),
    ("cross_a", "c9", "张三", "下周发布计划需要再确认"),
    ("cross_b", "c10", "张三", "下周发布计划已经确认，周五上线"),
    ("cross_noise", "c10", "李四", "发布会的场地已经订好了"),
    ("natural_old", "c11", "张三", "Aurora 退款需求已经确认"),
    ("natural_noise", "c11", "李四", "周末去逛街"),
]

QUERIES = [
    # (name, query, relevant_keys, focus)
    ("keyword_exact", "退款接口兼容性", {"exact"}, "exact"),
    ("synonym", "付款到账失败报错", {"synonym"}, "synonym"),
    ("pronoun_with_context", "那个什么时候要交 项目初版提交截止时间是周三下午三点", {"pronoun"}, "pronoun_context"),
    ("project_alias", "支付平台退款进展", {"project_old"}, "project_alias"),
    ("abbreviation", "api 兼容性", {"abbrev"}, "abbrev"),
    ("person_reference", "张三负责的登录接口", {"person_old"}, "person"),
    ("time_expression", "周三截止评审材料", {"time_old"}, "time"),
    ("task_status", "后端联调进度", {"status_old"}, "status"),
    ("cross_conversation_similar", "发布计划确认", {"cross_a", "cross_b"}, "cross"),
    ("natural_question", "上周说的退款需求现在怎么样了", {"natural_old"}, "natural"),
    ("irrelevant_query", "火星殖民计划", set(), "irrelevant"),
]


def _run_mode(user, *, synonyms: bool, project_alias: bool):
    k3 = k5 = 3
    mode_settings = override_settings(
        M7_RETRIEVAL_SYNONYMS_ENABLED=synonyms,
        M7_RETRIEVAL_PROJECT_ALIAS_ENABLED=project_alias,
    )
    with mode_settings:
        rows = []
        latency = []
        totals = {
            "k3_recall": 0.0,
            "k5_recall": 0.0,
            "k3_precision": 0.0,
            "k5_precision": 0.0,
            "k3_coverage": 0.0,
            "k5_coverage": 0.0,
            "cases": 0,
            "irrelevant_hits": 0,
        }
        for name, query, relevant_keys, focus in QUERIES:
            started = time.perf_counter()
            result = retrieve_evidence(user, query, include_memory=False)
            elapsed = (time.perf_counter() - started) * 1000
            latency.append(elapsed)
            hits = result.messages
            ids = [hit["id"] for hit in hits]
            relevant_ids = {hit["id"] for hit in hits if hit.get("_key") in relevant_keys}
            # The retrieval result doesn't carry test keys; map via content keys
            # outside using a message id map created by the caller.
            rows.append(
                {
                    "case": name,
                    "focus": focus,
                    "hit_ids": ids[:5],
                    "latency_ms": round(elapsed, 2),
                    "query": query,
                }
            )
        return rows, latency, totals


@pytest.mark.django_db
def test_retrieval_quality_metrics_before_after():
    user = get_user_model().objects.create_user(
        username="retrieval_eval", email="retrieval@example.invalid", password="StrongPass123!"
    )
    other = get_user_model().objects.create_user(
        username="retrieval_other", email="other@example.invalid", password="StrongPass123!"
    )
    Project.objects.create(
        user=user,
        name="Aurora 支付平台",
        keywords=["APay", "aurora"],
    )
    source = MessageSource.objects.create(user=user, kind="dingtalk", name="钉钉（DWS）")
    base = timezone.now()
    messages = {}
    for index, (key, conv, sender, content) in enumerate(CORPUS):
        message = ExternalMessage.objects.create(
            user=user,
            source=source,
            external_id=f"eval:{key}",
            conversation_id=conv,
            conversation_title=conv,
            sender_id=f"u-{sender}",
            sender_name=sender,
            content=content,
            content_type="text",
            received_at=base - timezone.timedelta(minutes=len(CORPUS) - index),
            sent_at=base - timezone.timedelta(minutes=len(CORPUS) - index),
            dedup_hash=f"retrieval-{key}".ljust(64, "0")[:64],
        )
        messages[key] = message
    other_source = MessageSource.objects.create(user=other, kind="dingtalk", name="钉钉（DWS）")
    ExternalMessage.objects.create(
        user=other,
        source=other_source,
        external_id="other-exact",
        conversation_id="c1",
        sender_name="他人",
        content="退款接口兼容性其它用户机密",
        received_at=base,
        sent_at=base,
        dedup_hash="o" * 64,
    )

    def evaluate(*, synonyms, project_alias):
        totals = {
            "k3_recall": 0.0,
            "k5_recall": 0.0,
            "k3_precision": 0.0,
            "k5_precision": 0.0,
            "k3_coverage": 0.0,
            "k5_coverage": 0.0,
            "cases": 0,
            "irrelevant_hits": 0,
        }
        rows = []
        latency = []
        with override_settings(
            M7_RETRIEVAL_SYNONYMS_ENABLED=synonyms,
            M7_RETRIEVAL_PROJECT_ALIAS_ENABLED=project_alias,
        ):
            for name, query, relevant_keys, focus in QUERIES:
                started = time.perf_counter()
                result = retrieve_evidence(user, query, include_memory=False)
                elapsed = (time.perf_counter() - started) * 1000
                latency.append(elapsed)
                hit_ids = [hit["id"] for hit in result.messages]
                relevant_ids = {messages[key].id for key in relevant_keys}
                row = {
                    "case": name,
                    "focus": focus,
                    "latency_ms": round(elapsed, 2),
                    "hit_keys": [
                        key for key, message in messages.items() if message.id in hit_ids
                    ],
                    "ranked_hit_keys": [
                        next(key for key, message in messages.items() if message.id == hit_id)
                        for hit_id in hit_ids
                    ],
                }
                if relevant_ids:
                    totals["cases"] += 1
                    for k, label in ((3, "k3"), (5, "k5")):
                        top = hit_ids[:k]
                        hit_relevant = set(top) & relevant_ids
                        recall = len(hit_relevant) / len(relevant_ids)
                        precision = len(hit_relevant) / max(1, len(top))
                        totals[f"{label}_recall"] += recall
                        totals[f"{label}_precision"] += precision
                        totals[f"{label}_coverage"] += 1.0 if hit_relevant else 0.0
                        row[f"{label}_recall"] = recall
                        row[f"{label}_precision"] = precision
                else:
                    totals["irrelevant_hits"] += len(hit_ids)
                    row["irrelevant_hits"] = len(hit_ids)
                rows.append(row)
        cases = max(1, totals["cases"])
        metrics = {
            "cases": totals["cases"],
            "recall_at_3": round(totals["k3_recall"] / cases, 4),
            "precision_at_3": round(totals["k3_precision"] / cases, 4),
            "recall_at_5": round(totals["k5_recall"] / cases, 4),
            "precision_at_5": round(totals["k5_precision"] / cases, 4),
            "evidence_coverage_at_3": round(totals["k3_coverage"] / cases, 4),
            "evidence_coverage_at_5": round(totals["k5_coverage"] / cases, 4),
            "irrelevant_hits": totals["irrelevant_hits"],
            "avg_latency_ms": round(sum(latency) / max(1, len(latency)), 2),
        }
        return metrics, rows

    baseline_metrics, baseline_rows = evaluate(synonyms=False, project_alias=False)
    enhanced_metrics, enhanced_rows = evaluate(synonyms=True, project_alias=True)
    print(
        json.dumps(
            {
                "corpus_messages": len(CORPUS),
                "queries": len(QUERIES),
                "baseline": baseline_metrics,
                "enhanced": enhanced_metrics,
                "baseline_cases": baseline_rows,
                "enhanced_cases": enhanced_rows,
            },
            ensure_ascii=False,
        )
    )

    assert baseline_metrics["irrelevant_hits"] == 0
    assert enhanced_metrics["recall_at_3"] >= baseline_metrics["recall_at_3"]
    assert enhanced_metrics["recall_at_3"] >= 0.85
    assert enhanced_metrics["recall_at_5"] >= enhanced_metrics["recall_at_3"]
    assert enhanced_metrics["irrelevant_hits"] == 0
    # User isolation: other user's identical-keyword message is never returned.
    with override_settings(M7_RETRIEVAL_SYNONYMS_ENABLED=True):
        result = retrieve_evidence(user, "退款接口兼容性", include_memory=False)
        assert all("其它用户机密" not in hit["content"] for hit in result.messages)
        assert retrieve_evidence(other, "退款接口兼容性", include_memory=False).messages
