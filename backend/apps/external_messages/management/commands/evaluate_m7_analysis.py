"""Evaluate the M7 analysis pipeline against a fixed synthetic scenario set.

IMPORTANT:
- Uses only synthetic, non-sensitive messages.
- By default uses the configured real DeepSeek provider only when ``--real``
  is passed; otherwise it refuses to run (to avoid accidental paid calls).
- Run against an isolated database. All synthetic users/data are deleted at
  the end unless ``--keep-data`` is given.
- Outputs metrics as JSON. Never prints API keys or credentials.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.external_messages.models import (
    AIInsight,
    AnalysisRun,
    ConversationAuthorization,
    EvidenceReference,
    ExternalMessage,
    MessageSource,
    TaskCandidate,
)
from apps.external_messages.m7.pipeline import run_analysis
from apps.external_messages.m7.scheduler import claim_next_run, schedule_for_message
from apps.projects.models import Project
from apps.tasks.models import Task


@dataclass
class Scenario:
    name: str
    messages: list[str]
    expect_task: bool = False
    expected_action: str = "create"
    expected_assignee: str | None = None
    expected_assignee_name: str | None = None
    expected_time_keywords: list[str] = field(default_factory=list)
    expect_no_normalized_due: bool = False
    expected_task_keywords: list[str] = field(default_factory=list)
    expected_evidence_index: int | None = None
    expect_single_task: bool = False
    expect_insight_kind: str | None = None
    existing_task: dict | None = None
    project: dict | None = None
    senders: list[str] | None = None
    expected_task_count: int | None = None
    expected_keywords_groups: list[list[str]] = field(default_factory=list)
    expected_assignees: list[tuple[str, str, str]] = field(default_factory=list)
    check_split: bool = False
    check_merge: bool = False


SCENARIOS: list[Scenario] = [
    Scenario(name="ordinary_chat", messages=["周末天气不错，出去走走吗？"]),
    Scenario(
        name="explicit_task",
        messages=["请你明天下午三点前把评审材料提交给老师"],
        expect_task=True,
        expected_assignee="current_user",
        expected_task_keywords=["评审", "材料"],
        expected_time_keywords=["明天", "三点"],
        expected_evidence_index=0,
        senders=["王老师"],
    ),
    Scenario(
        name="implicit_task",
        messages=["演示 PPT 还差最后一页，明天要用"],
        expect_task=True,
        expected_assignee="unassigned",
        expected_task_keywords=["PPT", "演示", "最后一页", "幻灯片"],
        expected_evidence_index=0,
        senders=["李四"],
    ),
    Scenario(
        name="project_progress",
        messages=["Aurora 支付平台的后端接口已经完成，前端联调还没开始"],
        expect_task=False,
        expect_insight_kind="progress",
        project={"name": "Aurora 支付平台", "keywords": ["Aurora", "支付"]},
    ),
    Scenario(
        name="deadline",
        messages=["项目初版必须在周五中午十二点之前提交"],
        expect_task=True,
        expected_assignee="unassigned",
        expected_task_keywords=["项目初版", "提交", "初版"],
        expected_time_keywords=["周五", "十二点"],
        expect_no_normalized_due=False,
        expected_evidence_index=0,
    ),
    Scenario(
        name="decision",
        messages=["会议决定了，退款功能优先级高于优惠券功能，先做退款"],
        expect_task=False,
        expect_insight_kind="decision",
    ),
    Scenario(
        name="risk",
        messages=["前端联调还没有完成，可能赶不上周五的发布窗口"],
        expect_task=False,
        expect_insight_kind="risk",
    ),
    Scenario(
        name="multi_message_context",
        messages=[
            "老师要求周三之前提交项目初版",
            "后端接口已经完成",
            "前端还没有联调",
            "还要补一份说明文档",
        ],
        expect_task=True,
        expected_assignee="unassigned",
        expected_task_keywords=["说明文档", "初版", "文档"],
        expected_evidence_index=3,
        expected_time_keywords=["周三"],
        expected_task_count=1,
        expected_keywords_groups=[["项目初版", "初版", "说明文档", "文档"]],
        check_merge=True,
    ),
    Scenario(
        name="task_update",
        messages=["老师把报告截止时间改到下周一了"],
        expect_task=True,
        expected_action="update",
        expected_assignee="unassigned",
        expected_task_keywords=["报告"],
        expected_time_keywords=["下周一", "周一"],
        existing_task={"title": "提交项目报告", "due_expression": "周五", "status": "todo"},
    ),
    Scenario(
        name="task_complete",
        messages=["项目周报已经提交完成了"],
        expect_task=True,
        expected_action="complete",
        expected_task_keywords=["周报"],
        existing_task={"title": "提交项目周报", "status": "todo"},
    ),
    Scenario(
        name="task_cancel",
        messages=["原定周五的团建活动取消了，不用再安排"],
        expect_task=True,
        expected_action="cancel",
        expected_task_keywords=["团建", "活动"],
        existing_task={"title": "安排周五团建活动", "status": "todo"},
    ),
    Scenario(name="no_task_chitchat", messages=["哈哈哈哈好的", "收到收到"]),
    Scenario(
        name="conflict",
        messages=["截止时间是周三", "不对，截止时间是周五"],
        expect_task=False,
        expect_insight_kind="conflict",
        senders=["张三", "李四"],
    ),
    Scenario(
        name="duplicate_task",
        messages=["记得提交项目初版", "别忘了周三前提交项目初版"],
        expect_task=True,
        expected_assignee="unassigned",
        expected_task_keywords=["项目初版"],
        expected_evidence_index=0,
        expect_single_task=True,
        expected_task_count=1,
        expected_keywords_groups=[["项目初版", "初版"]],
        check_merge=True,
    ),
    Scenario(
        name="unclear_assignee",
        messages=["我们需要有人整理一下测试用例"],
        expect_task=True,
        expected_assignee="unassigned",
        expected_task_keywords=["测试用例", "整理"],
    ),
    Scenario(
        name="unclear_deadline",
        messages=["有空的时候整理一下接口文档"],
        expect_task=True,
        expected_assignee="unassigned",
        expected_task_keywords=["接口文档", "文档"],
        expect_no_normalized_due=True,
    ),
    Scenario(
        name="multi_step_single_task",
        messages=["请完成登录接口开发、验证码联调和接口文档编写，作为一个完整交付任务明天提交"],
        expect_task=True,
        expected_assignee="unassigned",
        expected_task_keywords=["登录", "接口"],
        expected_evidence_index=0,
        expected_task_count=1,
        expected_keywords_groups=[["登录", "接口", "验证码", "文档"]],
        check_merge=True,
    ),
    Scenario(
        name="two_independent_tasks",
        messages=["请明天提交本周周报，周五之前预订评审会议室"],
        expect_task=True,
        expected_assignee="unassigned",
        expected_evidence_index=0,
        expected_task_count=2,
        expected_keywords_groups=[["周报"], ["会议室"]],
        check_split=True,
    ),
    Scenario(
        name="two_assignees",
        messages=["张三负责整理测试用例，李四负责补充接口文档"],
        expect_task=True,
        expected_assignee="other",
        expected_evidence_index=0,
        expected_task_count=2,
        expected_keywords_groups=[["测试用例"], ["接口文档"]],
        expected_assignees=[("测试用例", "other", "张三"), ("接口文档", "other", "李四")],
        check_split=True,
    ),
    Scenario(
        name="same_task_followup",
        messages=["登录接口还差验证码部分，周四前要交"],
        expect_task=True,
        expected_action="update",
        expected_assignee="unassigned",
        expected_task_keywords=["登录", "接口", "验证码"],
        expected_evidence_index=0,
        expected_task_count=1,
        expected_keywords_groups=[["登录", "接口", "验证码"]],
        existing_task={"title": "完成登录接口", "description": "完成登录接口开发与联调", "status": "todo"},
        check_merge=True,
    ),
    Scenario(
        name="task_progress_update",
        messages=["登录接口的验证码部分已经完成了"],
        expect_task=True,
        expected_action="update",
        expected_assignee="unassigned",
        expected_task_keywords=["登录", "接口"],
        expected_evidence_index=0,
        expected_task_count=1,
        expected_keywords_groups=[["登录", "接口", "验证码"]],
        existing_task={"title": "完成登录接口", "description": "完成登录接口开发与联调", "status": "doing"},
        check_merge=True,
    ),
    Scenario(
        name="plan_discussion_not_task",
        messages=["我们下周可以考虑要不要做数据导出功能，大家先讨论一下方案"],
        expect_task=False,
        expected_task_count=0,
    ),
    Scenario(
        name="chitchat_action_word",
        messages=["这个功能回头再说吧，大家先讨论一下，不用动手"],
        expect_task=False,
        expected_task_count=0,
    ),
]


class CountingLLM:
    def __init__(self, inner):
        self.inner = inner
        self.calls: list[dict] = []

    def chat(self, messages, *, temperature=None, max_tokens=None, json_mode=False):
        started = time.monotonic()
        error = None
        response = None
        try:
            response = self.inner.chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
            )
            return response
        except Exception as exc:  # noqa: BLE001 - metrics wrapper
            error = exc
            raise
        finally:
            self.calls.append(
                {
                    "elapsed_ms": round((time.monotonic() - started) * 1000),
                    "prompt_tokens": getattr(response, "prompt_tokens", None),
                    "completion_tokens": getattr(response, "completion_tokens", None),
                    "total_tokens": getattr(response, "total_tokens", None),
                    "finish_reason": getattr(response, "finish_reason", None),
                    "error": type(error).__name__ if error else None,
                }
            )


class Command(BaseCommand):
    help = "Run fixed synthetic M7 evaluation scenarios against DeepSeek."

    def add_arguments(self, parser):
        parser.add_argument("--real", action="store_true", help="Use real configured provider")
        parser.add_argument("--keep-data", action="store_true", help="Do not delete synthetic users")
        parser.add_argument("--scenario", default=None, help="Run only one scenario by name")
        parser.add_argument("--output", default=None, help="Write JSON metrics to a file")

    def handle(self, *args, **options):
        if not options["real"]:
            raise CommandError(
                "Refusing to call a paid provider without --real. "
                "Use --real on an isolated database with synthetic data."
            )
        from apps.ai.llm.factory import get_llm_client

        real_client = get_llm_client()
        llm = CountingLLM(real_client)
        scenarios = SCENARIOS
        if options["scenario"]:
            scenarios = [s for s in SCENARIOS if s.name == options["scenario"]]
            if not scenarios:
                raise CommandError(f"unknown scenario: {options['scenario']}")

        User = get_user_model()
        created_users = []
        results = []

        for index, scenario in enumerate(scenarios):
            username = f"m7e{uuid.uuid4().hex[:16]}"
            user = User.objects.create_user(
                username=username,
                email=f"{username}@example.invalid",
                password="EvalOnly123!",
            )
            created_users.append(user)
            project = None
            if scenario.project:
                project = Project.objects.create(user=user, **scenario.project)
            existing_task = None
            if scenario.existing_task:
                existing_task = Task.objects.create(
                    user=user,
                    title=scenario.existing_task["title"],
                    status=scenario.existing_task.get("status", "todo"),
                    due_expression=scenario.existing_task.get("due_expression", ""),
                    due_at=(
                        timezone.now() + timedelta(days=3)
                        if scenario.existing_task.get("due_expression")
                        else None
                    ),
                    project=project,
                )
            source, _ = MessageSource.objects.get_or_create(
                user=user, kind="dingtalk", name="钉钉（DWS）"
            )
            ConversationAuthorization.objects.update_or_create(
                user=user,
                source=source,
                conversation_id=f"eval-{scenario.name}",
                defaults={
                    "status": ConversationAuthorization.Status.AUTHORIZED,
                    "is_available": True,
                    "collection_enabled": True,
                    "upload_enabled": True,
                    "ai_analysis_enabled": True,
                },
            )
            base = timezone.now()
            messages = []
            senders = scenario.senders or ["张三"] * len(scenario.messages)
            for msg_index, content in enumerate(scenario.messages):
                message = ExternalMessage.objects.create(
                    user=user,
                    source=source,
                    external_id=f"eval:{scenario.name}:{msg_index}",
                    conversation_id=f"eval-{scenario.name}",
                    conversation_type="group",
                    conversation_title="评测群",
                    sender_id=f"u-{senders[msg_index % len(senders)]}",
                    sender_name=senders[msg_index % len(senders)],
                    content=content,
                    content_type="text",
                    received_at=base + timedelta(seconds=msg_index),
                    sent_at=base + timedelta(seconds=msg_index),
                    dedup_hash=f"{scenario.name}:{msg_index}".ljust(64, "0")[:64],
                )
                schedule_for_message(message)
                messages.append(message)

            run = claim_next_run()
            if run is None:
                results.append({"scenario": scenario.name, "error": "no_run"})
                continue
            attempts = 0
            while True:
                attempts += 1
                result = run_analysis(run, client=llm)
                if result.status == AnalysisRun.Status.SUCCEEDED:
                    break
                if result.status == AnalysisRun.Status.RETRY_WAITING and attempts < result.max_attempts:
                    AnalysisRun.objects.filter(pk=result.pk).update(
                        scheduled_at=timezone.now() - timedelta(seconds=1)
                    )
                    run = claim_next_run()
                    if run is None or run.pk != result.pk:
                        break
                    continue
                break

            run.refresh_from_db()
            candidates = list(TaskCandidate.objects.filter(user=user).order_by("id"))
            insights = list(AIInsight.objects.filter(user=user).exclude(kind="summary"))
            refs = list(
                EvidenceReference.objects.filter(user=user).select_related("message")
            )
            allowed_ids = {m.id for m in messages}
            refs_valid = all(
                ref.message_id in allowed_ids and ref.message.user_id == user.id and not ref.message.is_recalled
                for ref in refs
            )
            # Task matching
            matched = []
            group_matches = None
            if scenario.expect_task:
                action_candidates = [
                    c for c in candidates if c.action == scenario.expected_action
                ]
                if scenario.expected_keywords_groups:
                    group_matches = 0
                    for group in scenario.expected_keywords_groups:
                        group_candidates = [
                            c
                            for c in action_candidates
                            if any(
                                kw.lower() in (c.title + " " + c.description).lower()
                                for kw in group
                            )
                        ]
                        if group_candidates:
                            group_matches += 1
                            if not matched:
                                matched = [group_candidates[0]]
                    if not matched and action_candidates:
                        matched = [action_candidates[0]]
                else:
                    keyword_match = [
                        c
                        for c in action_candidates
                        if not scenario.expected_task_keywords
                        or any(
                            kw.lower() in (c.title + " " + c.description).lower()
                            for kw in scenario.expected_task_keywords
                        )
                    ]
                    if keyword_match:
                        matched = [keyword_match[0]]
                    elif action_candidates:
                        matched = [action_candidates[0]]
            primary = matched[0] if matched else None
            expected_count = (
                scenario.expected_task_count
                if scenario.expected_task_count is not None
                else (1 if scenario.expect_task else 0)
            )
            task_count_ok = len(candidates) == expected_count
            if group_matches is not None:
                task_matched_ok = scenario.expect_task and group_matches == len(
                    scenario.expected_keywords_groups
                ) and task_count_ok
            else:
                task_matched_ok = scenario.expect_task and primary is not None
            split_ok = None
            if scenario.check_split:
                split_ok = task_count_ok and (
                    group_matches is None
                    or group_matches == len(scenario.expected_keywords_groups)
                )
            merge_ok = None
            if scenario.check_merge:
                merge_ok = (
                    len(candidates) == 1
                    and primary is not None
                    and primary.action == scenario.expected_action
                    and (group_matches is None or group_matches >= 1)
                )
            multi_assignee_ok = None
            if scenario.expected_assignees:
                checks = []
                for keyword, expected_type, expected_name in scenario.expected_assignees:
                    matches = [
                        c
                        for c in candidates
                        if keyword.lower() in (c.title + " " + c.description).lower()
                    ]
                    checks.append(
                        bool(matches)
                        and matches[0].assignee_type == expected_type
                        and (matches[0].assignee_name or "") == expected_name
                    )
                multi_assignee_ok = all(checks) if checks else None
            evidence_ok = refs_valid
            if scenario.expected_evidence_index is not None and primary is not None:
                expected_msg_id = messages[scenario.expected_evidence_index].id
                evidence_ids = set(
                    primary.evidence_refs.values_list("message_id", flat=True)
                )
                evidence_ok = evidence_ok and expected_msg_id in evidence_ids
            assignee_ok = None
            if scenario.expected_assignee and primary is not None:
                assignee_ok = primary.assignee_type == scenario.expected_assignee
                if scenario.expected_assignee == "other" and scenario.expected_assignee_name:
                    assignee_ok = assignee_ok and primary.assignee_name == scenario.expected_assignee_name
            time_ok = None
            if scenario.expect_task and primary is not None:
                time_ok = True
                if scenario.expect_no_normalized_due and primary.normalized_due_at is not None:
                    time_ok = False
                if scenario.expected_time_keywords:
                    haystack = (primary.due_expression or "") + " " + (primary.description or "")
                    if not any(kw in haystack for kw in scenario.expected_time_keywords):
                        time_ok = False
            insight_kind_ok = None
            if scenario.expect_insight_kind:
                insight_kind_ok = any(i.kind == scenario.expect_insight_kind for i in insights)
            duplicate_ok = None
            if scenario.expect_single_task:
                duplicate_ok = len(candidates) == 1
            results.append(
                {
                    "scenario": scenario.name,
                    "run_status": run.status,
                    "run_error_code": run.error_code,
                    "attempts": run.attempts,
                    "tasks": [
                        {
                            "id": c.id,
                            "action": c.action,
                            "title": c.title,
                            "assignee_type": c.assignee_type,
                            "assignee_name": c.assignee_name,
                            "due_expression": c.due_expression,
                            "normalized_due_at": (
                                c.normalized_due_at.isoformat() if c.normalized_due_at else None
                            ),
                            "due_precision": c.due_precision,
                            "confidence": c.confidence,
                            "evidence_count": c.evidence_count,
                            "project": c.project.name if c.project_id else None,
                        }
                        for c in candidates
                    ],
                    "insights": [
                        {
                            "kind": i.kind,
                            "title": i.title,
                            "confidence": i.confidence,
                            "evidence_count": i.evidence_count,
                            "project": i.project.name if i.project_id else None,
                        }
                        for i in insights
                    ],
                    "expect_task": scenario.expect_task,
                    "expected_task_count": expected_count,
                    "actual_task_count": len(candidates),
                    "task_count_ok": task_count_ok,
                    "task_matched": task_matched_ok if scenario.expect_task else None,
                    "group_matches": group_matches,
                    "split_ok": split_ok,
                    "merge_ok": merge_ok,
                    "multi_assignee_ok": multi_assignee_ok,
                    "assignee_ok": assignee_ok,
                    "time_ok": time_ok,
                    "evidence_ok": evidence_ok if refs or primary else None,
                    "insight_kind_ok": insight_kind_ok,
                    "duplicate_ok": duplicate_ok,
                    "candidate_count": len(candidates),
                    "evidence_refs_total": len(refs),
                    "result_summary": run.result_summary or {},
                }
            )

        if not options["keep_data"]:
            User.objects.filter(id__in=[u.id for u in created_users]).delete()

        # Aggregate metrics
        expected_task_rows = [r for r in results if r.get("expect_task") is True]
        no_task_rows = [r for r in results if r.get("expect_task") is False]
        tp = sum(1 for r in expected_task_rows if r.get("task_matched"))
        fn = sum(1 for r in expected_task_rows if r.get("task_matched") is False)
        fp = sum(
            1
            for r in no_task_rows
            if r.get("candidate_count", 0) > 0 and r.get("insight_kind_ok") is not True
        )
        assignee_checked = [r for r in results if r.get("assignee_ok") is not None]
        time_checked = [r for r in results if r.get("time_ok") is not None]
        evidence_checked = [r for r in results if r.get("evidence_ok") is not None]
        insight_checked = [r for r in results if r.get("insight_kind_ok") is not None]
        duplicate_checked = [r for r in results if r.get("duplicate_ok") is not None]
        count_checked = [r for r in results if r.get("task_count_ok") is not None]
        split_checked = [r for r in results if r.get("split_ok") is not None]
        merge_checked = [r for r in results if r.get("merge_ok") is not None]
        multi_assignee_checked = [
            r for r in results if r.get("multi_assignee_ok") is not None
        ]
        total_calls = len(llm.calls)
        successes = [c for c in llm.calls if c["error"] is None]
        avg_latency = round(
            sum(c["elapsed_ms"] for c in successes) / max(1, len(successes)), 1
        )
        tokens = [c["total_tokens"] for c in successes if c["total_tokens"]]
        avg_tokens = round(sum(tokens) / max(1, len(tokens)), 1)
        succeeded_runs = sum(1 for r in results if r.get("run_status") == "succeeded")
        metrics = {
            "scenario_count": len(results),
            "real_deepseek_calls": total_calls,
            "runs_succeeded": succeeded_runs,
            "json_schema_pass_rate": round(succeeded_runs / max(1, len(results)), 4),
            "task_recognized": tp,
            "task_expected": len(expected_task_rows),
            "task_recall": round(tp / max(1, len(expected_task_rows)), 4),
            "task_false_positives": fp,
            "task_false_positive_rate": round(fp / max(1, len(no_task_rows)), 4),
            "task_false_negative_rate": round(fn / max(1, len(expected_task_rows)), 4),
            "assignee_accuracy": (
                round(
                    sum(1 for r in assignee_checked if r["assignee_ok"])
                    / max(1, len(assignee_checked)),
                    4,
                )
                if assignee_checked
                else None
            ),
            "time_accuracy": (
                round(
                    sum(1 for r in time_checked if r["time_ok"])
                    / max(1, len(time_checked)),
                    4,
                )
                if time_checked
                else None
            ),
            "evidence_accuracy": (
                round(
                    sum(1 for r in evidence_checked if r["evidence_ok"])
                    / max(1, len(evidence_checked)),
                    4,
                )
                if evidence_checked
                else None
            ),
            "insight_kind_accuracy": (
                round(
                    sum(1 for r in insight_checked if r["insight_kind_ok"])
                    / max(1, len(insight_checked)),
                    4,
                )
                if insight_checked
                else None
            ),
            "duplicate_task_rate": (
                round(
                    sum(1 for r in duplicate_checked if not r["duplicate_ok"])
                    / max(1, len(duplicate_checked)),
                    4,
                )
                if duplicate_checked
                else None
            ),
            "task_count_accuracy": (
                round(
                    sum(1 for r in count_checked if r["task_count_ok"])
                    / max(1, len(count_checked)),
                    4,
                )
                if count_checked
                else None
            ),
            "task_split_accuracy": (
                round(
                    sum(1 for r in split_checked if r["split_ok"])
                    / max(1, len(split_checked)),
                    4,
                )
                if split_checked
                else None
            ),
            "task_merge_accuracy": (
                round(
                    sum(1 for r in merge_checked if r["merge_ok"])
                    / max(1, len(merge_checked)),
                    4,
                )
                if merge_checked
                else None
            ),
            "multi_assignee_accuracy": (
                round(
                    sum(1 for r in multi_assignee_checked if r["multi_assignee_ok"])
                    / max(1, len(multi_assignee_checked)),
                    4,
                )
                if multi_assignee_checked
                else None
            ),
            "average_latency_ms": avg_latency,
            "average_total_tokens": avg_tokens,
            "total_tokens": sum(tokens),
            "provider_errors": [c["error"] for c in llm.calls if c["error"]],
        }
        payload = {"metrics": metrics, "scenarios": results}
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        if options["output"]:
            with open(options["output"], "w", encoding="utf-8") as handle:
                handle.write(text)
        self.stdout.write(text)
