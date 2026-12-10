from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.common.pagination import StandardPagination
from apps.memory.models import MemoryCandidate
from apps.memory.selectors import get_entry, list_entries
from apps.memory.serializers import (
    ForgetSerializer,
    MemoryCandidateSerializer,
    MemoryCandidateUpdateSerializer,
    MemoryEntryCreateSerializer,
    MemoryEntrySerializer,
    MemoryEntryUpdateSerializer,
    MemoryProfileSerializer,
    MemorySettingsSerializer,
)
from apps.memory.services import candidates as candidate_service
from apps.memory.services import settings as memory_settings
from apps.memory.services import write as write_service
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
        serializer = MemorySettingsSerializer(
            memory_settings.get_settings(request.user),
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        if "mode" not in serializer.validated_data:
            raise AppError(
                code=error_codes.VALIDATION_ERROR,
                message="mode 必填",
                status=400,
                details={"mode": ["只能是 normal、readonly 或 off"]},
            )
        settings_obj = memory_settings.set_mode(
            request.user,
            serializer.validated_data["mode"],
        )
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
