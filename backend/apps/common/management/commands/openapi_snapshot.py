"""Generate or check the committed OpenAPI snapshot (drf-spectacular)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Generate docs/api/openapi.yaml or verify it matches the current code (--check)."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="Fail if snapshot is stale")
        parser.add_argument("--output", default=None, help="Target path (default docs/api/openapi.yaml)")
        parser.add_argument("--no-validate", action="store_true", help="Skip spectacular validation")

    def handle(self, *args, **options):
        target = Path(options["output"] or (Path(settings.BASE_DIR).parent / "docs" / "api" / "openapi.yaml"))
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir) / "openapi.yaml"
            args = ["spectacular", "--file", str(tmp_path)]
            if not options["no_validate"]:
                args.append("--validate")
            call_command(*args, verbosity=0)
            generated = tmp_path.read_text(encoding="utf-8")
        if options["check"]:
            if not target.exists():
                raise CommandError(f"OpenAPI snapshot missing: {target}")
            current = target.read_text(encoding="utf-8")
            if current != generated:
                raise CommandError(
                    "OpenAPI snapshot is out of date. Run: python manage.py openapi_snapshot"
                )
            self.stdout.write(self.style.SUCCESS("OpenAPI snapshot is up to date"))
            return
        target.write_text(generated, encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"Wrote OpenAPI snapshot: {target}"))
