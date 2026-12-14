"""Worker for the idempotent memory operation queue.

    python manage.py process_memory_operations --once
    python manage.py process_memory_operations --loop --limit 20 --sleep 5
"""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.memory.services.operations import process_pending_operations


class Command(BaseCommand):
    help = "Process pending memory operations (Dreaming writes, archive, delete)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process one batch and exit.")
        parser.add_argument("--loop", action="store_true", help="Run continuously until interrupted.")
        parser.add_argument("--limit", type=int, default=None, help="Max operations per batch.")
        parser.add_argument(
            "--sleep", type=float, default=5.0, help="Seconds to sleep between empty batches."
        )

    def handle(self, *args, **options):
        loop = options["loop"]
        while True:
            close_old_connections()
            stats = process_pending_operations(limit=options["limit"])
            self.stdout.write(
                "memory operations: claimed={claimed} succeeded={succeeded} "
                "failed={failed} skipped={skipped}".format(**stats)
            )
            if not loop:
                break
            if stats["claimed"] == 0:
                time.sleep(max(1.0, options["sleep"]))
