"""Worker: push pending memory vector outbox rows to Qdrant.

    python manage.py sync_memory_vectors --once
    python manage.py sync_memory_vectors --loop --limit 50 --sleep 10

Requires MEMORY_VECTOR_ENABLED=true, a reachable Qdrant server and the local
embedding service. When either is unavailable rows stay pending and are retried.
"""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.memory.services.vector.sync import sync_once


class Command(BaseCommand):
    help = "Synchronize pending memory vector documents to Qdrant."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process one batch and exit.")
        parser.add_argument("--loop", action="store_true", help="Run continuously until interrupted.")
        parser.add_argument("--limit", type=int, default=None, help="Max documents per batch.")
        parser.add_argument(
            "--sleep", type=float, default=10.0, help="Seconds to sleep between empty batches."
        )

    def handle(self, *args, **options):
        loop = options["loop"]
        while True:
            close_old_connections()
            stats = sync_once(limit=options["limit"])
            self.stdout.write(
                "memory vectors: claimed={claimed} synced={synced} deleted={deleted} "
                "failed={failed} stale={stale}".format(**stats)
            )
            if not loop:
                break
            if stats["claimed"] == 0:
                time.sleep(max(1.0, options["sleep"]))
