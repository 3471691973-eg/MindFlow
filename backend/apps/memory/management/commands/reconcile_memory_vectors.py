"""Check (and optionally repair) PostgreSQL <-> Qdrant consistency.

    python manage.py reconcile_memory_vectors --dry-run
    python manage.py reconcile_memory_vectors
    python manage.py reconcile_memory_vectors --user-id 7 --rebuild
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.memory.services.vector.reconcile import rebuild_user, reconcile


class Command(BaseCommand):
    help = "Reconcile memory vectors with PostgreSQL, or rebuild a user's index."

    def add_arguments(self, parser):
        parser.add_argument("--user-id", type=int, default=None, help="Limit to one user.")
        parser.add_argument(
            "--rebuild",
            action="store_true",
            help="Delete and rebuild the user's vectors (requires --user-id).",
        )
        parser.add_argument("--dry-run", action="store_true", help="Report only, no changes.")

    def handle(self, *args, **options):
        user_id = options["user_id"]
        user = None
        if user_id is not None:
            user = get_user_model().objects.filter(pk=user_id).first()
            if user is None:
                raise CommandError(f"user {user_id} not found")

        if options["rebuild"]:
            if user is None:
                raise CommandError("--rebuild requires --user-id")
            result = rebuild_user(user)
            self.stdout.write(f"rebuild user={user_id}: {result}")
            return

        result = reconcile(user=user, dry_run=options["dry_run"])
        self.stdout.write(f"reconcile: {result}")
