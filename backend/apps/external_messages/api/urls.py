from django.urls import path

from .views import (
    MessageDetailView,
    MessageIngestView,
    MessageInsightConfirmView,
    MessageInsightIgnoreView,
    MessageInsightListView,
    MessageListView,
    MessageSyncDetailView,
    MessageSyncListCreateView,
)

urlpatterns = [
    path("ingest", MessageIngestView.as_view(), name="messages-ingest"),
    path("insights", MessageInsightListView.as_view(), name="messages-insights"),
    path(
        "insights/<int:insight_id>/confirm",
        MessageInsightConfirmView.as_view(),
        name="messages-insight-confirm",
    ),
    path(
        "insights/<int:insight_id>/ignore",
        MessageInsightIgnoreView.as_view(),
        name="messages-insight-ignore",
    ),
    path("", MessageListView.as_view(), name="messages-list"),
    path("<int:message_id>", MessageDetailView.as_view(), name="messages-detail"),
    path("sync-records", MessageSyncListCreateView.as_view(), name="messages-sync-records"),
    path(
        "sync-records/<int:sync_id>",
        MessageSyncDetailView.as_view(),
        name="messages-sync-record-detail",
    ),
]
