"""Read-only migration preflight report (never applies migrations)."""

from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder


class Command(BaseCommand):
    help = "Inspect database migration state and print a read-only JSON preflight report."

    def add_arguments(self, parser):
        parser.add_argument("--fail-on-pending", action="store_true")

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        executor = MigrationExecutor(connection)
        loader = executor.loader
        leaves = loader.graph.leaf_nodes()
        applied = set(
            MigrationRecorder(connection)
            .migration_qs.values_list("app", "name")
        )
        pending = []
        # Use the full migration plan (includes non-leaf pending dependencies).
        for migration, _backwards in executor.migration_plan(leaves):
            key = (migration.app_label, migration.name)
            if key not in applied:
                pending.append(f"{migration.app_label}.{migration.name}")
        leaf_conflicts = {}
        by_app: dict[str, list[str]] = {}
        for app, name in leaves:
            by_app.setdefault(app, []).append(name)
        for app, names in by_app.items():
            if len(names) > 1:
                leaf_conflicts[app] = names
        report = {
            "engine": db.get("ENGINE"),
            "database": {
                "name": db.get("NAME"),
                "host": db.get("HOST"),
                "port": db.get("PORT"),
            },
            "applied_migrations": len(applied),
            "pending_migrations": sorted(pending),
            "pending_count": len(pending),
            "leaf_conflicts": leaf_conflicts,
            "backup_required_before_migrate": bool(pending),
            "notes": [
                "This command is read-only and never executes migrations.",
                "Back up the database before running migrate in any shared environment.",
                "Prefer isolated database verification before the development database.",
                "Verify rollback only on isolated databases; destructive rollback on real data is forbidden.",
            ],
        }
        if options["fail_on_pending"] and pending:
            self.stderr.write(json.dumps(report, ensure_ascii=False, indent=2))
            raise SystemExit(1)
        self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2))
