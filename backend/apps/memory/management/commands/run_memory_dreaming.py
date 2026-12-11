"""Dreaming worker: incremental long-term memory maintenance.

    python manage.py run_memory_dreaming --once
    python manage.py run_memory_dreaming --once --enqueue   # scheduled mode
    python manage.py run_memory_dreaming --loop --enqueue --sleep 300
    python manage.py run_memory_dreaming --user-id 7        # one user, synchronous
"""

from __future__ import annotations

import time

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from apps.memory.services.dreaming import (
    enqueue_scheduled_runs,
    process_pending_runs,
    run_for_user,
)


class Command(BaseCommand):
    help = "Run incremental Dreaming maintenance for one or more users."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process one batch and exit.")
        parser.add_argument("--loop", action="store_true", help="Run continuously until interrupted.")
        parser.add_argument("--enqueue", action="store_true", help="Enqueue scheduled runs first.")
        parser.add_argument("--limit", type=int, default=None, help="Max runs per batch.")
        parser.add_argument("--user-id", type=int, default=None, help="Run for one user now.")
        parser.add_argument(
            "--sleep", type=float, default=60.0, help="Seconds to sleep between empty batches."
        )

    def handle(self, *args, **options):
        user_id = options["user_id"]
        if user_id is not None:
            user = get_user_model().objects.filter(pk=user_id).first()
            if user is None:
                raise CommandError(f"user {user_id} not found")
            run = run_for_user(user)
            self.stdout.write(
                f"dreaming user={user_id} status={run.status} counts={run.counts}"
            )
            return

        loop = options["loop"]
        while True:
            close_old_connections()
            enqueued = 0
            if options["enqueue"]:
                enqueued = enqueue_scheduled_runs(limit=options["limit"])
            stats = process_pending_runs(limit=options["limit"])
            self.stdout.write(
                "dreaming batch: enqueued={0} claimed={claimed} succeeded={succeeded} "
                "failed={failed}".format(enqueued, **stats)
            )
            if not loop:
                break
            if stats["claimed"] == 0:
                time.sleep(max(1.0, options["sleep"]))
