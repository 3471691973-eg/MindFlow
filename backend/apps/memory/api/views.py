from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination
from apps.memory.models import MemoryAuditLog, MemoryCandidate, MemoryDreamingRun
from apps.memory.selectors import get_entry, list_entries
from apps.memory.serializers import (
    ForgetSerializer,
    MemoryAuditLogSerializer,
    MemoryCandidateSerializer,
    MemoryCandidateUpdateSerializer,
    MemoryDreamingRunSerializer,
    MemoryEntryCreateSerializer,
    MemoryEntrySerializer,
    MemoryEntryUpdateSerializer,
    MemoryProfileSerializer,
    MemorySettingsSerializer,
    MemoryVectorStatusSerializer,
)
from apps.memory.services import candidates as candidate_service
from apps.memory.services import dreaming as dreaming_service
from apps.memory.services import settings as memory_settings
from apps.memory.services import write as write_service
from apps.memory.services.retrieval import retrieve_scored
from apps.memory.services.summary import get_profile, profile_usage


@extend_schema_view(get=extend_schema(responses={200: MemoryProfileSerializer}, operation_id="memory_profile"))
class MemoryProfileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MemoryProfileSerializer},
        operation_id="memory_profile",
    )
    def get(self, request):
        settings_obj = memory_settings.get_settings(request.user)
        profile = get_profile(request.user)
        return Response(
            MemoryProfileSerializer(
                {
                    "mode": settings_obj.mode,
                    "content": profile.content,
                    "version": profile.version,
                    "generated_at": profile.generated_at,
                    "usage": profile_usage(request.user),
                }
            ).data
        )


@extend_schema_view(
    get=extend_schema(responses={200: MemoryEntrySerializer(many=True)}, operation_id="memory_entries_list"),
    post=extend_schema(request=MemoryEntryCreateSerializer, responses={201: MemoryEntrySerializer, 200: MemoryEntrySerializer}, operation_id="memory_entries_create"),
)
class MemoryEntryListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(
        responses={200: MemoryEntrySerializer(many=True)},
        operation_id="memory_entries_list",
    )
    def get(self, request):
        entries = list_entries(
            request.user,
            category=request.query_params.get("category"),
            status=request.query_params.get("status"),
            search=request.query_params.get("search"),
            ordering=request.query_params.get("ordering", "-importance"),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(entries, request)
        return paginator.get_paginated_response(MemoryEntrySerializer(page, many=True).data)

    @extend_schema(
        request=MemoryEntryCreateSerializer,
        responses={201: MemoryEntrySerializer, 200: MemoryEntrySerializer},
        operation_id="memory_entries_create",
    )
    def post(self, request):
        serializer = MemoryEntryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry, created = write_service.create_entry(
            request.user,
            text=serializer.validated_data["text"],
            category=serializer.validated_data["category"],
            keywords=serializer.validated_data.get("keywords"),
            importance=serializer.validated_data.get("importance", 5),
            confidence=serializer.validated_data.get("confidence", 1.0),
            evidence=serializer.validated_data.get("evidence", ""),
            expires_at=serializer.validated_data.get("expires_at"),
            never_mention=serializer.validated_data.get("never_mention", False),
        )
        return Response(
            MemoryEntrySerializer(entry).data,
            status=201 if created else 200,
        )


@extend_schema_view(
    get=extend_schema(responses={200: MemoryEntrySerializer}, operation_id="memory_entry_detail"),
    patch=extend_schema(request=MemoryEntryUpdateSerializer, responses={200: MemoryEntrySerializer}, operation_id="memory_entry_update"),
    delete=extend_schema(responses={204: None}, operation_id="memory_entry_delete"),
)
class MemoryEntryDetailView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(
        responses={200: MemoryEntrySerializer},
        operation_id="memory_entry_detail",
    )
    def get(self, request, entry_id: int):
        return Response(MemoryEntrySerializer(get_entry(request.user, entry_id)).data)

    @extend_schema(
        request=MemoryEntryUpdateSerializer,
        responses={200: MemoryEntrySerializer},
        operation_id="memory_entry_update",
    )
    def patch(self, request, entry_id: int):
        entry = get_entry(request.user, entry_id)
        serializer = MemoryEntryUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = write_service.update_entry(
            request.user,
            entry,
            **serializer.validated_data,
        )
        return Response(MemoryEntrySerializer(entry).data)

    @extend_schema(responses={204: None}, operation_id="memory_entry_delete")
    def delete(self, request, entry_id: int):
        write_service.soft_delete_entry(request.user, get_entry(request.user, entry_id))
        return Response(status=204)


@extend_schema_view(post=extend_schema(responses={200: MemoryEntrySerializer}, operation_id="memory_entry_archive"))
class MemoryEntryArchiveView(APIView):
    serializer_class = MemoryEntrySerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(
        responses={200: MemoryEntrySerializer},
        operation_id="memory_entry_archive",
    )
    def post(self, request, entry_id: int):
        entry = write_service.archive_entry(
            request.user,
            get_entry(request.user, entry_id),
        )
        return Response(MemoryEntrySerializer(entry).data)


@extend_schema_view(
    get=extend_schema(responses={200: MemorySettingsSerializer}, operation_id="memory_settings_get"),
    patch=extend_schema(request=MemorySettingsSerializer, responses={200: MemorySettingsSerializer}, operation_id="memory_settings_update"),
)
class MemorySettingsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MemorySettingsSerializer},
        operation_id="memory_settings_get",
    )
    def get(self, request):
        return Response(MemorySettingsSerializer(memory_settings.get_settings(request.user)).data)

    @extend_schema(
        request=MemorySettingsSerializer,
        responses={200: MemorySettingsSerializer},
        operation_id="memory_settings_update",
    )
    def patch(self, request):
        settings_obj = memory_settings.get_settings(request.user)
        serializer = MemorySettingsSerializer(
            settings_obj,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not data:
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="至少提供一个要修改的字段",
                status=400,
            )
        if "mode" in data:
            settings_obj = memory_settings.set_mode(request.user, data["mode"])
        update_fields = [
            field
            for field in (
                "auto_write_enabled",
                "auto_write_threshold",
                "pending_threshold",
                "dreaming_enabled",
                "retrieval_top_k",
                "max_active_entries",
            )
            if field in data
        ]
        if update_fields:
            for field in update_fields:
                setattr(settings_obj, field, data[field])
            settings_obj.save(update_fields=update_fields + ["updated_at"])
        return Response(MemorySettingsSerializer(settings_obj).data)


@extend_schema_view(get=extend_schema(responses={200: MemoryCandidateSerializer(many=True)}, operation_id="memory_candidates_list"))
class MemoryCandidateListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MemoryCandidateSerializer(many=True)},
        operation_id="memory_candidates_list",
    )
    def get(self, request):
        status = request.query_params.get("status", MemoryCandidate.Status.PENDING)
        queryset = candidate_service.list_candidates(request.user, status=status)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            MemoryCandidateSerializer(page, many=True).data
        )


@extend_schema_view(
    get=extend_schema(responses={200: MemoryCandidateSerializer}, operation_id="memory_candidate_detail"),
    patch=extend_schema(request=MemoryCandidateUpdateSerializer, responses={200: MemoryCandidateSerializer}, operation_id="memory_candidate_update"),
)
class MemoryCandidateDetailView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(
        responses={200: MemoryCandidateSerializer},
        operation_id="memory_candidate_detail",
    )
    def get(self, request, candidate_id: int):
        return Response(
            MemoryCandidateSerializer(
                candidate_service.get_candidate(request.user, candidate_id)
            ).data
        )

    @extend_schema(
        request=MemoryCandidateUpdateSerializer,
        responses={200: MemoryCandidateSerializer},
        operation_id="memory_candidate_update",
    )
    def patch(self, request, candidate_id: int):
        candidate = candidate_service.get_candidate(request.user, candidate_id)
        serializer = MemoryCandidateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        candidate = candidate_service.update_candidate(
            request.user,
            candidate,
            **serializer.validated_data,
        )
        return Response(MemoryCandidateSerializer(candidate).data)


@extend_schema_view(post=extend_schema(responses={200: OpenApiTypes.OBJECT}, operation_id="memory_candidate_confirm"))
class MemoryCandidateConfirmView(APIView):
    serializer_class = MemoryCandidateSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(
        responses={200: OpenApiTypes.OBJECT},
        operation_id="memory_candidate_confirm",
    )
    def post(self, request, candidate_id: int):
        candidate = candidate_service.get_candidate(request.user, candidate_id)
        entry, candidate = candidate_service.confirm_candidate(request.user, candidate)
        return Response(
            {
                "candidate": MemoryCandidateSerializer(candidate).data,
                "entry": MemoryEntrySerializer(entry).data,
            }
        )


@extend_schema_view(post=extend_schema(responses={200: MemoryCandidateSerializer}, operation_id="memory_candidate_reject"))
class MemoryCandidateRejectView(APIView):
    serializer_class = MemoryCandidateSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(
        responses={200: MemoryCandidateSerializer},
        operation_id="memory_candidate_reject",
    )
    def post(self, request, candidate_id: int):
        candidate = candidate_service.get_candidate(request.user, candidate_id)
        candidate = candidate_service.reject_candidate(request.user, candidate)
        return Response(MemoryCandidateSerializer(candidate).data)


@extend_schema_view(post=extend_schema(request=ForgetSerializer, responses={200: OpenApiTypes.OBJECT}, operation_id="memory_forget"))
class MemoryForgetView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(
        request=ForgetSerializer,
        responses={200: OpenApiTypes.OBJECT},
        operation_id="memory_forget",
    )
    def post(self, request):
        serializer = ForgetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        scope = serializer.validated_data["scope"]
        if scope == "entry":
            entry = write_service.archive_entry(
                request.user,
                get_entry(request.user, serializer.validated_data["entry_id"]),
            )
            return Response({"scope": scope, "entry": MemoryEntrySerializer(entry).data})
        if scope == "turn":
            result = write_service.forget_turn(
                request.user,
                serializer.validated_data["message_id"],
            )
            return Response({"scope": scope, **result})
        if scope == "never_mention":
            if serializer.validated_data.get("entry_id"):
                entry = write_service.set_never_mention(
                    request.user,
                    get_entry(request.user, serializer.validated_data["entry_id"]),
                    True,
                )
                return Response(
                    {"scope": scope, "entry": MemoryEntrySerializer(entry).data}
                )
            topic, created = write_service.create_never_mention_topic(
                request.user,
                serializer.validated_data["topic"],
            )
            return Response(
                {
                    "scope": scope,
                    "topic": topic.topic,
                    "created": created,
                }
            )
        if scope == "allow_mention":
            if serializer.validated_data.get("entry_id"):
                entry = write_service.set_never_mention(
                    request.user,
                    get_entry(request.user, serializer.validated_data["entry_id"]),
                    False,
                )
                return Response(
                    {"scope": scope, "entry": MemoryEntrySerializer(entry).data}
                )
            removed = write_service.allow_mention_topic(
                request.user,
                serializer.validated_data["topic"],
            )
            return Response({"scope": scope, "removed": removed})
        settings_obj = memory_settings.set_mode(request.user, "off")
        return Response({"scope": scope, "mode": settings_obj.mode})


@extend_schema_view(
    get=extend_schema(
        responses={200: MemoryDreamingRunSerializer(many=True)},
        operation_id="memory_dreaming_list",
    ),
    post=extend_schema(
        responses={202: MemoryDreamingRunSerializer},
        operation_id="memory_dreaming_trigger",
    ),
)
class MemoryDreamingView(APIView):
    serializer_class = MemoryDreamingRunSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(
        responses={200: MemoryDreamingRunSerializer(many=True)},
        operation_id="memory_dreaming_list",
    )
    def get(self, request):
        runs = MemoryDreamingRun.objects.filter(user=request.user).order_by("-created_at")[:20]
        return Response(MemoryDreamingRunSerializer(runs, many=True).data)

    @extend_schema(
        responses={202: MemoryDreamingRunSerializer},
        operation_id="memory_dreaming_trigger",
    )
    def post(self, request):
        run = dreaming_service.enqueue_run(
            request.user, trigger=MemoryDreamingRun.Trigger.MANUAL
        )
        return Response(MemoryDreamingRunSerializer(run).data, status=202)


@extend_schema_view(
    get=extend_schema(
        responses={200: MemoryDreamingRunSerializer},
        operation_id="memory_dreaming_detail",
    )
)
class MemoryDreamingDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MemoryDreamingRunSerializer},
        operation_id="memory_dreaming_detail",
    )
    def get(self, request, run_id: int):
        run = MemoryDreamingRun.objects.filter(user=request.user, id=run_id).first()
        if run is None:
            raise AppError(
                code=error_codes.MEMORY_DREAMING_NOT_FOUND,
                message="Dreaming 记录不存在",
                status=404,
            )
        return Response(MemoryDreamingRunSerializer(run).data)


@extend_schema_view(
    get=extend_schema(
        responses={200: MemoryAuditLogSerializer(many=True)},
        operation_id="memory_audit_list",
    )
)
class MemoryAuditView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MemoryAuditLogSerializer(many=True)},
        operation_id="memory_audit_list",
    )
    def get(self, request):
        queryset = MemoryAuditLog.objects.filter(user=request.user)
        action = request.query_params.get("action")
        if action:
            queryset = queryset.filter(action=action)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(
            MemoryAuditLogSerializer(page, many=True).data
        )


@extend_schema_view(
    get=extend_schema(responses={200: OpenApiTypes.OBJECT}, operation_id="memory_search")
)
class MemorySearchView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "memory_write"

    @extend_schema(responses={200: OpenApiTypes.OBJECT}, operation_id="memory_search")
    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if not query:
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="q 不能为空",
                status=400,
            )
        try:
            limit = int(request.query_params.get("limit", 0))
        except (TypeError, ValueError):
            limit = 0
        limit = limit if 1 <= limit <= 50 else None
        ranked = retrieve_scored(request.user, query, limit=limit)
        return Response(
            {
                "query": query,
                "results": [
                    {"entry": MemoryEntrySerializer(entry).data, "score": score}
                    for entry, score in ranked
                ],
            }
        )


@extend_schema_view(
    get=extend_schema(
        responses={200: MemoryVectorStatusSerializer},
        operation_id="memory_vector_status",
    )
)
class MemoryVectorStatusView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: MemoryVectorStatusSerializer},
        operation_id="memory_vector_status",
    )
    def get(self, request):
        from django.conf import settings as django_settings

        from apps.memory.services.vector import get_store
        from apps.memory.services.vector.sync import pending_count

        available = False
        try:
            available = bool(get_store().available)
        except Exception:  # noqa: BLE001
            available = False
        return Response(
            {
                "enabled": bool(django_settings.MEMORY_VECTOR_ENABLED),
                "available": available,
                "counts": pending_count(request.user),
            }
        )
