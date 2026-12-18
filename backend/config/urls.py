"""Root URL configuration for MindFlow."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.common.urls")),
    path("api/v1/auth/", include("apps.users.urls")),
    path("api/v1/ai/", include("apps.ai.api.urls")),
    path("api/v1/memory/", include("apps.memory.api.urls")),
    path("api/v1/messages/", include("apps.external_messages.api.urls")),
    path("api/v1/agent/", include("apps.agent.api.urls")),
    path("api/v1/projects/", include("apps.projects.api.urls")),
    path("api/v1/tasks/", include("apps.tasks.api.urls")),
    path(
        "api/schema/",
        SpectacularAPIView.as_view(permission_classes=[AllowAny]),
        name="schema",
    ),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[AllowAny]),
        name="swagger-ui",
    ),
]
