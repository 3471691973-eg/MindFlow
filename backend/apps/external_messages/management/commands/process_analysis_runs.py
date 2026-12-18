"""Durable M7 analysis worker (DB-backed, no Celery).

Usage:
  python manage.py process_analysis_runs --once
  python manage.py process_analysis_runs --loop --sleep 10
"""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.external_messages.m7.pipeline import process_next_run
from apps.external_messages.m7.scheduler import recover_stale_runs


class Command(BaseCommand):
    help = "Process pending M7 conversation analysis runs."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--loop", action="store_true")
        parser.add_argument("--limit", type=int, default=20)
        parser.add_argument("--sleep", type=float, default=10.0)

    def handle(self, *args, **options):
        while True:
            recovered = recover_stale_runs()
            if recovered:
                self.stdout.write(f"recovered stale analysis runs: {recovered}")
            processed = failed = 0
            for _ in range(max(1, options["limit"])):
                run = process_next_run()
                if run is None:
                    break
                if run.status == "succeeded":
                    processed += 1
                    self.stdout.write(
                        self.style.SUCCESS(
                            f"run {run.id}: succeeded {run.result_summary}"
                        )
                    )
                else:
                    failed += 1
                    self.stderr.write(
                        f"run {run.id}: {run.status} code={run.error_code}"
                    )
            self.stdout.write(
                f"analysis batch done at {timezone.now().isoformat()} "
                f"processed={processed} failed={failed}"
            )
            if not options["loop"]:
                break
            time.sleep(options["sleep"])
