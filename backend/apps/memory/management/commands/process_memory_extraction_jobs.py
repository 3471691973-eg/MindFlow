"""Worker command for durable memory extraction jobs.

Run once (cron/systemd timer):
    python manage.py process_memory_extraction_jobs --once

Run continuously (systemd service):
    python manage.py process_memory_extraction_jobs --loop

Stop with SIGINT/SIGTERM. A crashed worker's processing job is recovered as
failed after MEMORY_EXTRACTION_STALE_MINUTES and retried while under the
attempt limit.
"""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.memory.services.extraction_jobs import process_pending_jobs


class Command(BaseCommand):
    help = "Process memory candidate extraction jobs from the database queue."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process one batch and exit.")
        parser.add_argument("--loop", action="store_true", help="Run continuously until interrupted.")
        parser.add_argument("--limit", type=int, default=None, help="Max jobs per batch.")
        parser.add_argument(
            "--sleep",
            type=float,
            default=5.0,
            help="Seconds to sleep between empty batches in --loop mode.",
        )

    def handle(self, *args, **options):
        loop = options["loop"]
        if not loop:
            options["once"] = True

        while True:
            close_old_connections()
            stats = process_pending_jobs(limit=options["limit"])
            self.stdout.write(
                "memory extraction batch: claimed={claimed} succeeded={succeeded} failed={failed}".format(
                    **stats
                )
            )
            if not loop:
                break
            if stats["claimed"] == 0:
                time.sleep(max(1.0, options["sleep"]))
