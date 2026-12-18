"""Minimal project model used for AI context association.

Projects are user-managed containers; AI analysis may *suggest* an association
but never mutates a project without explicit user confirmation.
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q


class Project(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "active"
        PAUSED = "paused", "paused"
        ARCHIVED = "archived", "archived"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    goals = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    keywords = ArrayField(
        models.CharField(max_length=50),
        default=list,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "projects"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "name"],
                condition=Q(deleted_at__isnull=True),
                name="uq_projects_user_name",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["active", "paused", "archived"]),
                name="ck_projects_status",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"], name="idx_projects_user_status"),
            models.Index(fields=["user", "updated_at"], name="idx_projects_user_updated"),
        ]

    def __str__(self) -> str:
        return f"{self.name}"
