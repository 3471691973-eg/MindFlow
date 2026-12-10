from django.urls import path

from .views import (
    MemoryCandidateConfirmView,
    MemoryCandidateDetailView,
    MemoryCandidateListView,
    MemoryCandidateRejectView,
    MemoryEntryArchiveView,
    MemoryEntryDetailView,
    MemoryEntryListCreateView,
    MemoryForgetView,
    MemoryProfileView,
    MemorySettingsView,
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
]
