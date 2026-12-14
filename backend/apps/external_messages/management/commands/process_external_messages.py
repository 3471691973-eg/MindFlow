"""Analyze pending external messages with the configured LLM.

Run as a durable worker (no Celery):
  python manage.py process_external_messages --once
  python manage.py process_external_messages --loop --sleep 10
"""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.ai.llm.base import LLMError
from apps.external_messages.analysis import analyze_message
from apps.external_messages.models import ExternalMessage


class Command(BaseCommand):
    help = "Analyze pending external messages and create insight/task/memory candidates."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run one batch and exit.")
        parser.add_argument("--loop", action="store_true", help="Run continuously.")
        parser.add_argument("--limit", type=int, default=20)
        parser.add_argument("--sleep", type=float, default=10.0)
        parser.add_argument("--message-id", type=int, default=None)
        parser.add_argument("--force", action="store_true")

    def handle(self, *args, **options):
        if options["message_id"]:
            queryset = ExternalMessage.objects.filter(id=options["message_id"])
        else:
            queryset = ExternalMessage.objects.filter(
                ai_status__in=[ExternalMessage.AIStatus.PENDING, ExternalMessage.AIStatus.FAILED],
                deleted_at__isnull=True,
            ).order_by("received_at")[: options["limit"]]

        while True:
            processed = failed = 0
            for message in queryset:
                try:
                    insights = analyze_message(message, force=options["force"])
                    processed += 1
                    self.stdout.write(
                        self.style.SUCCESS(
                            f"message {message.id}: {len(insights)} insights"
                        )
                    )
                except LLMError as exc:
                    failed += 1
                    message.ai_status = ExternalMessage.AIStatus.FAILED
                    message.save(update_fields=["ai_status", "updated_at"])
                    self.stderr.write(f"message {message.id}: AI failed: {exc.code}")
                except Exception as exc:  # noqa: BLE001 - worker must continue
                    failed += 1
                    message.ai_status = ExternalMessage.AIStatus.FAILED
                    message.save(update_fields=["ai_status", "updated_at"])
                    self.stderr.write(f"message {message.id}: failed: {type(exc).__name__}")
            self.stdout.write(
                f"batch done at {timezone.now().isoformat()} processed={processed} failed={failed}"
            )
            if not options["loop"]:
                break
            time.sleep(options["sleep"])
