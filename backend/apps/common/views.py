"""Public infrastructure endpoints."""

import logging

from django.conf import settings
from django.db import connection
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import HealthResponseSerializer

logger = logging.getLogger(__name__)


class HealthView(APIView):
    """Liveness/readiness endpoint used by the Android smoke test."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses=HealthResponseSerializer)
    def get(self, request):
        database_status = "ok"
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception as exc:  # noqa: BLE001 - health must not crash
            database_status = "unavailable"
            logger.warning("Health check database probe failed: %s", exc.__class__.__name__)

        service_status = "ok" if database_status == "ok" else "degraded"
        return Response(
            {
                "status": service_status,
                "service": "mindflow-api",
                "version": settings.APP_VERSION,
                "environment": settings.ENVIRONMENT,
                "timestamp": timezone.now().isoformat(timespec="seconds").replace("+00:00", "Z"),
                "database": database_status,
            }
        )
