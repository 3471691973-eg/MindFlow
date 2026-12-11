from django.urls import path

from .views import (
    MemoryAuditView,
    MemoryCandidateConfirmView,
    MemoryCandidateDetailView,
    MemoryCandidateListView,
    MemoryCandidateRejectView,
    MemoryDreamingDetailView,
    MemoryDreamingView,
    MemoryEntryArchiveView,
    MemoryEntryDetailView,
    MemoryEntryListCreateView,
    MemoryForgetView,
    MemoryProfileView,
    MemorySearchView,
    MemorySettingsView,
    MemoryVectorStatusView,
)

urlpatterns = [
    path("profile/", MemoryProfileView.as_view(), name="memory-profile"),
    path("entries/", MemoryEntryListCreateView.as_view(), name="memory-entries"),
    path("entries/<int:entry_id>/", MemoryEntryDetailView.as_view(), name="memory-entry-detail"),
    path(
        "entries/<int:entry_id>/archive/",
        MemoryEntryArchiveView.as_view(),
        name="memory-entry-archive",
    ),
    path("settings/", MemorySettingsView.as_view(), name="memory-settings"),
    path("candidates/", MemoryCandidateListView.as_view(), name="memory-candidates"),
    path(
        "candidates/<int:candidate_id>/",
        MemoryCandidateDetailView.as_view(),
        name="memory-candidate-detail",
    ),
    path(
        "candidates/<int:candidate_id>/confirm/",
        MemoryCandidateConfirmView.as_view(),
        name="memory-candidate-confirm",
    ),
    path(
        "candidates/<int:candidate_id>/reject/",
        MemoryCandidateRejectView.as_view(),
        name="memory-candidate-reject",
    ),
    path("forget/", MemoryForgetView.as_view(), name="memory-forget"),
    path("search/", MemorySearchView.as_view(), name="memory-search"),
    path("audit/", MemoryAuditView.as_view(), name="memory-audit"),
    path("dreaming/", MemoryDreamingView.as_view(), name="memory-dreaming"),
    path(
        "dreaming/<int:run_id>/",
        MemoryDreamingDetailView.as_view(),
        name="memory-dreaming-detail",
    ),
    path(
        "vector/status/",
        MemoryVectorStatusView.as_view(),
        name="memory-vector-status",
    ),
]
