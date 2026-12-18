from __future__ import annotations

from datetime import datetime, timedelta, timezone as dt_timezone

from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination

from ..models import (
    AIInsight,
    AnalysisFeedback,
    AnalysisRun,
    ConversationAuthorization,
    ConversationContext,
    EvidenceReference,
    ExternalMessage,
    MessageSyncRecord,
    TaskCandidate,
)
from ..serializers import (
    AIInsightDetailSerializer,
    AIInsightSerializer,
    AnalysisContextUpdateSerializer,
    AnalysisFeedbackSerializer,
    AnalysisRunSerializer,
    AnalysisStatusSerializer,
    AnalysisTriggerResponseSerializer,
    AnalysisTriggerSerializer,
    ConversationContextSerializer,
    EvidenceReferenceSerializer,
    IntelligenceObservabilitySerializer,
    IntelligenceOverviewSerializer,
    NoteSerializer,
    ProjectFeedSerializer,
    TaskCandidateAcceptResponseSerializer,
    TaskCandidateDetailSerializer,
    TaskCandidateSerializer,
    TaskCandidateUpdateSerializer,
)
from ..m7 import intelligence as intelligence_service
from ..m7.scheduler import (
    schedule_analysis,
    schedule_for_message,
)
from apps.projects.models import Project
from apps.projects.serializers import ProjectSerializer


def _parse_dt_param(value: str | None, name: str):
    if not value:
        return None
    parsed = parse_datetime(value)
    if parsed is None:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message=f"{name} 不是合法时间",
            status=400,
        )
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, dt_timezone.utc)
    return parsed


def _get_project_or_404(user, project_id):
    project = Project.objects.filter(
        user=user, id=project_id, deleted_at__isnull=True
    ).first()
    if project is None:
        raise AppError(
            code=error_codes.PROJECT_NOT_FOUND,
            message="项目不存在",
            status=404,
        )
    return project


class AnalysisRunListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: AnalysisRunSerializer(many=True)},
        operation_id="messages_analysis_runs_list",
    )
    def get(self, request):
        queryset = AnalysisRun.objects.filter(user=request.user).select_related("source")
        status = request.query_params.get("status")
        conversation_id = request.query_params.get("conversation_id")
        source = request.query_params.get("source")
        if status:
            queryset = queryset.filter(status=status)
        if conversation_id:
            queryset = queryset.filter(conversation_id=conversation_id)
        if source:
            queryset = queryset.filter(source__kind=source)
        queryset = queryset.order_by("-created_at", "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            AnalysisRunSerializer(page, many=True).data
        )

    @extend_schema(
        request=AnalysisTriggerSerializer,
        responses={202: AnalysisTriggerResponseSerializer},
        operation_id="messages_analysis_runs_trigger",
    )
    def post(self, request):
        serializer = AnalysisTriggerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        conversation_id = data.get("conversation_id") or None
        source = data.get("source") or None
        if source and source not in MessageSourceKinds:
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="不支持的 source",
                status=400,
            )
        if conversation_id:
            from ..m7.authorization import (
                assert_ai_analysis_allowed,
                is_conversation_source,
            )

            kinds = set()
            if source:
                kinds.add(source)
            else:
                kinds.update(
                    ConversationContext.objects.filter(
                        user=request.user, conversation_id=conversation_id
                    ).values_list("source__kind", flat=True)[:10]
                )
                if not kinds:
                    kinds.update(
                        ExternalMessage.objects.filter(
                            user=request.user,
                            conversation_id=conversation_id,
                            deleted_at__isnull=True,
                        ).values_list("source__kind", flat=True)[:10]
                    )
            for kind in kinds:
                if is_conversation_source(kind):
                    assert_ai_analysis_allowed(
                        request.user, kind, conversation_id
                    )

        if conversation_id and not ConversationContext.objects.filter(
            user=request.user, conversation_id=conversation_id
        ).exists():
            # Backfill contexts for legacy messages that predate M7 scheduling.
            legacy = ExternalMessage.objects.filter(
                user=request.user,
                deleted_at__isnull=True,
                ai_status=ExternalMessage.AIStatus.PENDING,
            )
            if source:
                legacy = legacy.filter(source__kind=source)
            if conversation_id:
                legacy = legacy.filter(conversation_id=conversation_id)
            seen = set()
            for message in legacy.select_related("source")[:200]:
                key = (message.source_id, message.conversation_id)
                if key in seen:
                    continue
                seen.add(key)
                schedule_for_message(message)

        runs = schedule_analysis(
            request.user,
            source_kind=source,
            conversation_id=conversation_id,
            force=data.get("force", False),
            trigger=AnalysisRun.Trigger.MANUAL,
        )
        if conversation_id and not runs:
            exists = ConversationContext.objects.filter(
                user=request.user, conversation_id=conversation_id
            ).exists()
            if not exists:
                raise AppError(
                    code=error_codes.CONVERSATION_NOT_FOUND,
                    message="会话不存在",
                    status=404,
                )
        body = {
            "scheduled": len(runs),
            "runs": AnalysisRunSerializer(runs, many=True).data,
        }
        return Response(body, status=202)


class AnalysisRunDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: AnalysisRunSerializer},
        operation_id="messages_analysis_run_detail",
    )
    def get(self, request, run_id: int):
        run = AnalysisRun.objects.filter(user=request.user, id=run_id).select_related(
            "source"
        ).first()
        if run is None:
            raise AppError(
                code=error_codes.ANALYSIS_RUN_NOT_FOUND,
                message="分析任务不存在",
                status=404,
            )
        return Response(AnalysisRunSerializer(run).data)


class AnalysisRunRetryView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: AnalysisRunSerializer},
        operation_id="messages_analysis_run_retry",
    )
    def post(self, request, run_id: int):
        run = AnalysisRun.objects.filter(user=request.user, id=run_id).first()
        if run is None:
            raise AppError(
                code=error_codes.ANALYSIS_RUN_NOT_FOUND,
                message="分析任务不存在",
                status=404,
            )
        if run.status in AnalysisRun.ACTIVE_STATUSES:
            raise AppError(
                code=error_codes.ANALYSIS_RUN_STATE_INVALID,
                message="分析任务正在进行中",
                status=409,
            )
        if run.status == AnalysisRun.Status.SUCCEEDED:
            raise AppError(
                code=error_codes.ANALYSIS_RUN_STATE_INVALID,
                message="分析任务已成功，无需重试",
                status=409,
            )
        active = AnalysisRun.objects.filter(
            user=request.user,
            source=run.source,
            conversation_id=run.conversation_id,
            status__in=AnalysisRun.ACTIVE_STATUSES,
        ).exclude(pk=run.pk).first()
        if active is not None:
            raise AppError(
                code=error_codes.CONFLICT,
                message="该会话已有进行中的分析任务",
                status=409,
            )
        run.status = AnalysisRun.Status.PENDING
        run.attempts = 0
        run.error_code = ""
        run.error_message = ""
        run.finished_at = None
        run.scheduled_at = timezone.now()
        run.trigger = AnalysisRun.Trigger.RETRY
        run.save(
            update_fields=[
                "status",
                "attempts",
                "error_code",
                "error_message",
                "finished_at",
                "scheduled_at",
                "trigger",
                "updated_at",
            ]
        )
        return Response(AnalysisRunSerializer(run).data)


class AnalysisStatusView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: AnalysisStatusSerializer},
        operation_id="messages_analysis_status",
    )
    def get(self, request):
        conversation_id = request.query_params.get("conversation_id")
        source = request.query_params.get("source")
        if not conversation_id:
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="conversation_id 必填",
                status=400,
            )
        queryset = ConversationContext.objects.filter(
            user=request.user, conversation_id=conversation_id
        ).select_related("source")
        if source:
            queryset = queryset.filter(source__kind=source)
        context = queryset.first()
        if context is None:
            raise AppError(
                code=error_codes.CONVERSATION_NOT_FOUND,
                message="会话不存在",
                status=404,
            )
        runs = AnalysisRun.objects.filter(
            user=request.user,
            source=context.source,
            conversation_id=conversation_id,
        ).select_related("source")[:10]
        latest = runs[0] if runs else None
        return Response(
            {
                "context": ConversationContextSerializer(context).data,
                "latest_run": AnalysisRunSerializer(latest).data if latest else None,
                "recent_runs": AnalysisRunSerializer(runs, many=True).data,
            }
        )


class AnalysisContextListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ConversationContextSerializer(many=True)},
        operation_id="messages_analysis_contexts_list",
    )
    def get(self, request):
        queryset = ConversationContext.objects.filter(user=request.user).select_related(
            "source"
        )
        source = request.query_params.get("source")
        enabled = request.query_params.get("analysis_enabled")
        if source:
            queryset = queryset.filter(source__kind=source)
        if enabled in {"true", "false", "1", "0"}:
            queryset = queryset.filter(analysis_enabled=enabled in {"true", "1"})
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            ConversationContextSerializer(page, many=True).data
        )


class AnalysisContextDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ConversationContextSerializer},
        operation_id="messages_analysis_context_detail",
    )
    def get(self, request, context_id: int):
        context = ConversationContext.objects.filter(
            user=request.user, id=context_id
        ).select_related("source").first()
        if context is None:
            raise AppError(
                code=error_codes.CONVERSATION_NOT_FOUND,
                message="会话不存在",
                status=404,
            )
        return Response(ConversationContextSerializer(context).data)

    @extend_schema(
        request=AnalysisContextUpdateSerializer,
        responses={200: ConversationContextSerializer},
        operation_id="messages_analysis_context_update",
    )
    def patch(self, request, context_id: int):
        context = ConversationContext.objects.filter(
            user=request.user, id=context_id
        ).select_related("source").first()
        if context is None:
            raise AppError(
                code=error_codes.CONVERSATION_NOT_FOUND,
                message="会话不存在",
                status=404,
            )
        serializer = AnalysisContextUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enabled = serializer.validated_data["analysis_enabled"]
        was_enabled = context.analysis_enabled
        context.analysis_enabled = enabled
        context.save(update_fields=["analysis_enabled", "updated_at"])
        if enabled and not was_enabled:
            from ..m7.scheduler import schedule_run_for_context

            reset_ids = []
            pending_messages = ExternalMessage.objects.filter(
                user=request.user,
                source=context.source,
                deleted_at__isnull=True,
                ai_status=ExternalMessage.AIStatus.SKIPPED,
                filter_reason="conversation_excluded",
            )
            if context.conversation_id.startswith("__none__:"):
                pending_messages = pending_messages.filter(conversation_id__isnull=True)
            else:
                pending_messages = pending_messages.filter(
                    conversation_id=context.conversation_id
                )
            for message in pending_messages:
                message.ai_status = ExternalMessage.AIStatus.PENDING
                message.filter_reason = None
                message.ai_processed_at = None
                message.save(
                    update_fields=[
                        "ai_status",
                        "filter_reason",
                        "ai_processed_at",
                        "updated_at",
                    ]
                )
                reset_ids.append(message.id)
            if reset_ids:
                context.pending_analysis = True
                context.pending_message_count = len(reset_ids)
                context.save(
                    update_fields=[
                        "pending_analysis",
                        "pending_message_count",
                        "updated_at",
                    ]
                )
            schedule_run_for_context(context, trigger=AnalysisRun.Trigger.SCHEDULED)
        return Response(ConversationContextSerializer(context).data)


class AIInsightListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: AIInsightSerializer(many=True)},
        operation_id="messages_ai_insights_list",
    )
    def get(self, request):
        queryset = (
            AIInsight.objects.filter(user=request.user)
            .select_related("project")
            .prefetch_related("evidence_refs__message__source")
        )
        kind = request.query_params.get("kind")
        status = request.query_params.get("status")
        project_id = request.query_params.get("project_id")
        conversation_id = request.query_params.get("conversation_id")
        since = _parse_dt_param(request.query_params.get("since"), "since")
        until = _parse_dt_param(request.query_params.get("until"), "until")
        if kind:
            queryset = queryset.filter(kind=kind)
        if status:
            queryset = queryset.filter(status=status)
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        if conversation_id:
            queryset = queryset.filter(conversation_id=conversation_id)
        if since:
            queryset = queryset.filter(created_at__gte=since)
        if until:
            queryset = queryset.filter(created_at__lte=until)
        ordering = request.query_params.get("ordering")
        if ordering in {"created_at", "-created_at", "confidence", "-confidence"}:
            queryset = queryset.order_by(ordering, "-id")
        else:
            queryset = queryset.order_by("-created_at", "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            AIInsightSerializer(page, many=True).data
        )


class AIInsightDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: AIInsightDetailSerializer},
        operation_id="messages_ai_insight_detail",
    )
    def get(self, request, insight_id: int):
        insight = intelligence_service.get_insight(request.user, insight_id)
        insight = (
            AIInsight.objects.filter(pk=insight.pk)
            .select_related("project", "analysis_run")
            .prefetch_related("evidence_refs__message__source")
            .first()
        )
        data = AIInsightSerializer(insight).data
        data["feedback"] = AnalysisFeedbackSerializer(
            insight.feedback.all(), many=True
        ).data
        return Response(data)


class AIInsightEvidenceView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: EvidenceReferenceSerializer(many=True)},
        operation_id="messages_ai_insight_evidence",
    )
    def get(self, request, insight_id: int):
        insight = intelligence_service.get_insight(request.user, insight_id)
        refs = EvidenceReference.objects.filter(
            user=request.user, insight=insight
        ).select_related("message__source")
        return Response(EvidenceReferenceSerializer(refs, many=True).data)


class AIInsightConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=NoteSerializer,
        responses={200: AIInsightSerializer},
        operation_id="messages_ai_insight_confirm",
    )
    def post(self, request, insight_id: int):
        insight = intelligence_service.get_insight(request.user, insight_id)
        note = str(request.data.get("note") or "") if isinstance(request.data, dict) else ""
        insight = intelligence_service.confirm_insight(request.user, insight, note=note)
        insight = (
            AIInsight.objects.filter(pk=insight.pk)
            .select_related("project")
            .prefetch_related("evidence_refs__message__source")
            .first()
        )
        return Response(AIInsightSerializer(insight).data)


class AIInsightIgnoreView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=NoteSerializer,
        responses={200: AIInsightSerializer},
        operation_id="messages_ai_insight_ignore",
    )
    def post(self, request, insight_id: int):
        insight = intelligence_service.get_insight(request.user, insight_id)
        note = str(request.data.get("note") or "") if isinstance(request.data, dict) else ""
        insight = intelligence_service.ignore_insight(request.user, insight, note=note)
        insight = (
            AIInsight.objects.filter(pk=insight.pk)
            .select_related("project")
            .prefetch_related("evidence_refs__message__source")
            .first()
        )
        return Response(AIInsightSerializer(insight).data)


class TaskCandidateListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: TaskCandidateSerializer(many=True)},
        operation_id="messages_task_candidates_list",
    )
    def get(self, request):
        queryset = (
            TaskCandidate.objects.filter(user=request.user)
            .select_related("project", "target_task", "accepted_task")
            .prefetch_related("evidence_refs__message__source")
        )
        status = request.query_params.get("status")
        action = request.query_params.get("action")
        project_id = request.query_params.get("project_id")
        conversation_id = request.query_params.get("conversation_id")
        if status:
            queryset = queryset.filter(status=status)
        if action:
            queryset = queryset.filter(action=action)
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        if conversation_id:
            queryset = queryset.filter(conversation_id=conversation_id)
        ordering = request.query_params.get("ordering")
        if ordering in {"created_at", "-created_at", "confidence", "-confidence"}:
            queryset = queryset.order_by(ordering, "-id")
        else:
            queryset = queryset.order_by("-created_at", "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            TaskCandidateSerializer(page, many=True).data
        )


class TaskCandidateDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: TaskCandidateDetailSerializer},
        operation_id="messages_task_candidate_detail",
    )
    def get(self, request, candidate_id: int):
        candidate = intelligence_service.get_task_candidate(request.user, candidate_id)
        candidate = (
            TaskCandidate.objects.filter(pk=candidate.pk)
            .select_related("project", "target_task", "accepted_task")
            .prefetch_related("evidence_refs__message__source")
            .first()
        )
        data = TaskCandidateSerializer(candidate).data
        data["feedback"] = AnalysisFeedbackSerializer(
            candidate.feedback.all(), many=True
        ).data
        return Response(data)

    @extend_schema(
        request=TaskCandidateUpdateSerializer,
        responses={200: TaskCandidateSerializer},
        operation_id="messages_task_candidate_update",
    )
    def patch(self, request, candidate_id: int):
        candidate = intelligence_service.get_task_candidate(request.user, candidate_id)
        candidate = intelligence_service.edit_task_candidate(
            request.user, candidate, request.data
        )
        candidate = intelligence_service.get_task_candidate(request.user, candidate.id)
        return Response(TaskCandidateSerializer(candidate).data)


class TaskCandidateEvidenceView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: EvidenceReferenceSerializer(many=True)},
        operation_id="messages_task_candidate_evidence",
    )
    def get(self, request, candidate_id: int):
        candidate = intelligence_service.get_task_candidate(request.user, candidate_id)
        refs = EvidenceReference.objects.filter(
            user=request.user, task_candidate=candidate
        ).select_related("message__source")
        return Response(EvidenceReferenceSerializer(refs, many=True).data)


class TaskCandidateAcceptView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=TaskCandidateUpdateSerializer,
        responses={200: TaskCandidateAcceptResponseSerializer},
        operation_id="messages_task_candidate_accept",
    )
    def post(self, request, candidate_id: int):
        candidate = intelligence_service.get_task_candidate(request.user, candidate_id)
        body = request.data if isinstance(request.data, dict) else {}
        candidate, task = intelligence_service.accept_task_candidate(
            request.user, candidate, body
        )
        from apps.tasks.serializers import TaskSerializer

        candidate = intelligence_service.get_task_candidate(request.user, candidate.id)
        return Response(
            {
                "candidate": TaskCandidateSerializer(candidate).data,
                "task": TaskSerializer(task).data,
            }
        )


class TaskCandidateIgnoreView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=NoteSerializer,
        responses={200: TaskCandidateSerializer},
        operation_id="messages_task_candidate_ignore",
    )
    def post(self, request, candidate_id: int):
        candidate = intelligence_service.get_task_candidate(request.user, candidate_id)
        note = str(request.data.get("note") or "") if isinstance(request.data, dict) else ""
        candidate = intelligence_service.ignore_task_candidate(
            request.user, candidate, note=note
        )
        candidate = intelligence_service.get_task_candidate(request.user, candidate.id)
        return Response(TaskCandidateSerializer(candidate).data)


class AnalysisFeedbackListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: AnalysisFeedbackSerializer(many=True)},
        operation_id="messages_analysis_feedback_list",
    )
    def get(self, request):
        queryset = AnalysisFeedback.objects.filter(user=request.user)
        action = request.query_params.get("action")
        insight_id = request.query_params.get("insight_id")
        candidate_id = request.query_params.get("task_candidate_id")
        if action:
            queryset = queryset.filter(action=action)
        if insight_id:
            queryset = queryset.filter(insight_id=insight_id)
        if candidate_id:
            queryset = queryset.filter(task_candidate_id=candidate_id)
        queryset = queryset.order_by("-created_at", "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            AnalysisFeedbackSerializer(page, many=True).data
        )


class IntelligenceOverviewView(APIView):
    """Workbench overview: today's summary, important items, risk, candidates."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: IntelligenceOverviewSerializer},
        operation_id="messages_intelligence_overview",
    )
    def get(self, request):
        now = timezone.now()
        since = _parse_dt_param(request.query_params.get("since"), "since")
        until = _parse_dt_param(request.query_params.get("until"), "until") or now
        if since is None:
            start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
            since = start_of_day - timedelta(days=1)
        project_id = request.query_params.get("project_id")

        insights = (
            AIInsight.objects.filter(
                user=request.user, created_at__gte=since, created_at__lte=until
            )
            .select_related("project")
            .prefetch_related("evidence_refs__message__source")
        )
        if project_id:
            insights = insights.filter(project_id=project_id)
        important_kinds = [
            "notification",
            "decision",
            "deadline",
            "update",
            "requirement",
            "progress",
            "event",
            "problem",
            "commitment",
            "cancellation",
            "project",
        ]
        important = list(
            insights.filter(kind__in=important_kinds)
            .exclude(status=AIInsight.Status.IGNORED)
            .order_by("-created_at", "-id")[:20]
        )
        risks = list(
            insights.filter(kind__in=["risk", "conflict"])
            .exclude(status=AIInsight.Status.IGNORED)
            .order_by("-created_at", "-id")[:20]
        )
        summaries = list(
            insights.filter(kind=AIInsight.Kind.SUMMARY)
            .order_by("-created_at", "-id")[:10]
        )
        candidates_qs = (
            TaskCandidate.objects.filter(
                user=request.user, created_at__gte=since, created_at__lte=until
            )
            .select_related("project", "target_task", "accepted_task")
            .prefetch_related("evidence_refs__message__source")
        )
        if project_id:
            candidates_qs = candidates_qs.filter(project_id=project_id)
        pending_candidates = list(
            candidates_qs.filter(status=TaskCandidate.Status.PENDING).order_by(
                "-created_at", "-id"
            )[:20]
        )
        contexts = list(
            ConversationContext.objects.filter(user=request.user)
            .select_related("source")
            .exclude(summary="")
            .order_by("-updated_at")[:10]
        )
        if project_id:
            project = _get_project_or_404(request.user, project_id)
            projects = [project]
        else:
            projects = list(
                Project.objects.filter(
                    user=request.user, deleted_at__isnull=True
                ).order_by("-updated_at")[:20]
            )
        project_payload = [
            {
                "id": project.id,
                "name": project.name,
                "status": project.status,
                "keywords": project.keywords,
                "pending_insights": AIInsight.objects.filter(
                    user=request.user,
                    project=project,
                    status=AIInsight.Status.PENDING,
                ).count(),
                "pending_task_candidates": TaskCandidate.objects.filter(
                    user=request.user,
                    project=project,
                    status=TaskCandidate.Status.PENDING,
                ).count(),
            }
            for project in projects
        ]
        recent_runs = AnalysisRun.objects.filter(user=request.user).select_related(
            "source"
        ).order_by("-created_at", "-id")[:10]
        return Response(
            {
                "window": {
                    "from": since.isoformat(),
                    "to": until.isoformat(),
                },
                "summaries": {
                    "insights": AIInsightSerializer(summaries, many=True).data,
                    "conversations": ConversationContextSerializer(
                        contexts, many=True
                    ).data,
                },
                "important": AIInsightSerializer(important, many=True).data,
                "risk": AIInsightSerializer(risks, many=True).data,
                "task_candidates": TaskCandidateSerializer(
                    pending_candidates, many=True
                ).data,
                "projects": project_payload,
                "analysis_runs": AnalysisRunSerializer(recent_runs, many=True).data,
                "counts": {
                    "important": len(important),
                    "risks": len(risks),
                    "task_candidates": len(pending_candidates),
                    "summaries": len(summaries),
                },
            }
        )


class ProjectFeedView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: ProjectFeedSerializer},
        operation_id="messages_intelligence_project_feed",
    )
    def get(self, request):
        project_id = request.query_params.get("project_id")
        if not project_id:
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="project_id 必填",
                status=400,
            )
        try:
            project_id_int = int(project_id)
        except (TypeError, ValueError):
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="project_id 必须是整数",
                status=400,
            ) from None
        project = _get_project_or_404(request.user, project_id_int)
        insights = (
            AIInsight.objects.filter(user=request.user, project=project)
            .select_related("project")
            .prefetch_related("evidence_refs__message__source")
            .order_by("-created_at", "-id")[:50]
        )
        candidates = (
            TaskCandidate.objects.filter(user=request.user, project=project)
            .select_related("project", "target_task", "accepted_task")
            .prefetch_related("evidence_refs__message__source")
            .order_by("-created_at", "-id")[:50]
        )
        tasks = project.tasks.filter(deleted_at__isnull=True).order_by(
            "-updated_at", "-id"
        )[:50]
        from apps.tasks.serializers import TaskSerializer

        return Response(
            {
                "project": ProjectSerializer(project).data,
                "insights": AIInsightSerializer(insights, many=True).data,
                "task_candidates": TaskCandidateSerializer(candidates, many=True).data,
                "tasks": TaskSerializer(tasks, many=True).data,
            }
        )


MessageSourceKinds = {
    "android_notification",
    "android_share",
    "dingtalk",
    "feishu",
}


class IntelligenceObservabilityView(APIView):
    """User-scoped pipeline metrics (no message content or secrets)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: IntelligenceObservabilitySerializer},
        operation_id="messages_intelligence_observability",
    )
    def get(self, request):
        user = request.user
        auth_qs = ConversationAuthorization.objects.filter(user=user)
        status_counts = {
            row["status"]: row["count"]
            for row in auth_qs.filter(is_available=True)
            .values("status")
            .annotate(count=Count("id"))
        }
        unavailable_count = auth_qs.filter(is_available=False).count()
        authorizations = {
            "total": auth_qs.count(),
            "unauthorized": status_counts.get("unauthorized", 0),
            "authorized": status_counts.get("authorized", 0),
            "paused": status_counts.get("paused", 0),
            "revoked": status_counts.get("revoked", 0),
            "unavailable": unavailable_count,
            "effective_collection": 0,
            "effective_upload": 0,
            "effective_ai_analysis": 0,
        }
        from ..m7.authorization import permissions_for

        for auth in auth_qs.select_related("source"):
            perms = permissions_for(auth)
            authorizations["effective_collection"] += int(perms["collection"])
            authorizations["effective_upload"] += int(perms["upload"])
            authorizations["effective_ai_analysis"] += int(perms["ai_analysis"])

        contexts = ConversationContext.objects.filter(user=user)
        run_qs = AnalysisRun.objects.filter(user=user)
        run_status = {
            row["status"]: row["count"]
            for row in run_qs.values("status").annotate(count=Count("id"))
        }
        finished = run_qs.filter(finished_at__isnull=False, started_at__isnull=False)
        durations = [
            (run.finished_at - run.started_at).total_seconds() * 1000
            for run in finished.only("started_at", "finished_at")
            if run.finished_at and run.started_at
        ]
        tokens = [run.total_tokens for run in run_qs.only("total_tokens") if run.total_tokens]
        succeeded = run_status.get("succeeded", 0)
        final_count = sum(
            run_status.get(status, 0) for status in ("succeeded", "failed")
        )
        duplicates_sum = sum(
            int((run.result_summary or {}).get("duplicates", 0) or 0)
            for run in run_qs.only("result_summary")
        )
        analysis_runs = {
            **run_status,
            "total": run_qs.count(),
            "success_rate": round(succeeded / max(1, final_count), 4),
            "failure_rate": round(run_status.get("failed", 0) / max(1, final_count), 4),
            "average_duration_ms": round(
                sum(durations) / max(1, len(durations)), 1
            ),
            "average_tokens": round(sum(tokens) / max(1, len(tokens)), 1),
            "total_tokens": sum(tokens),
            "duplicate_skips": duplicates_sum,
        }

        candidate_qs = TaskCandidate.objects.filter(user=user)
        candidate_status = {
            row["status"]: row["count"]
            for row in candidate_qs.values("status").annotate(count=Count("id"))
        }
        accepted = candidate_status.get("accepted", 0) + candidate_status.get("edited", 0)
        total_candidates = candidate_qs.count()
        task_candidates = {
            **candidate_status,
            "total": total_candidates,
            "acceptance_rate": round(accepted / max(1, total_candidates), 4),
        }
        message_qs = ExternalMessage.objects.filter(user=user, deleted_at__isnull=True)
        message_summary = {
            "total": message_qs.count(),
            "by_ai_status": {
                row["ai_status"]: row["count"]
                for row in message_qs.values("ai_status").annotate(count=Count("id"))
            },
        }
        sync_qs = MessageSyncRecord.objects.filter(user=user)
        sync_summary = {
            "total": sync_qs.count(),
            "by_status": {
                row["status"]: row["count"]
                for row in sync_qs.values("status").annotate(count=Count("id"))
            },
        }
        return Response(
            {
                "authorizations": authorizations,
                "contexts": {
                    "total": contexts.count(),
                    "pending": contexts.filter(pending_analysis=True).count(),
                    "pending_messages": sum(
                        contexts.values_list("pending_message_count", flat=True)
                    ),
                },
                "analysis_runs": analysis_runs,
                "task_candidates": task_candidates,
                "messages": message_summary,
                "sync_records": sync_summary,
            }
        )
