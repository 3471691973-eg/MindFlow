from django.urls import path

from .views import TaskCompleteView, TaskConfirmView, TaskDetailView, TaskListCreateView

urlpatterns = [
    path("", TaskListCreateView.as_view(), name="tasks-list"),
    path("<int:task_id>", TaskDetailView.as_view(), name="tasks-detail"),
    path("<int:task_id>/confirm", TaskConfirmView.as_view(), name="tasks-confirm"),
    path("<int:task_id>/complete", TaskCompleteView.as_view(), name="tasks-complete"),
]
