import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from ...historical_archive import migrate_archive
from ...models import (
    LegacyCompilationFile,
    LegacyExerciseCase,
    LegacyExerciseCaseFile,
    LegacySubmission,
)


def references():
    keys = LegacySubmission.objects.exclude(aws_key__isnull=True).exclude(aws_key="")
    for key in keys.values_list("aws_key", flat=True).iterator(chunk_size=1000):
        yield f"commits/{key}"
    for pk in LegacyExerciseCase.objects.values_list("pk", flat=True).iterator(
        chunk_size=1000
    ):
        yield f"cases/{pk}/in"
        yield f"cases/{pk}/out"
    for pk, name in LegacyExerciseCaseFile.objects.values_list(
        "exercise_case_id", "path"
    ).iterator(chunk_size=1000):
        yield f"cases/{pk}/files/{name}"
    for pk, name in LegacyCompilationFile.objects.values_list(
        "exercise_id", "path"
    ).iterator(chunk_size=1000):
        yield f"files/compilationfiles/{pk}/{name}"

    # The exercise_files table belongs to the PHP schema and has no Django model.
    with connection.cursor() as cursor:
        cursor.execute("SELECT exercise_id, path FROM exercise_files")
        while rows := cursor.fetchmany(1000):
            for pk, name in rows:
                yield f"files/exercisefiles/{pk}/{name}"


class Command(BaseCommand):
    help = "Check or copy a local export of the legacy archive using the restored database."

    def add_arguments(self, parser):
        parser.add_argument("source", type=Path)
        parser.add_argument(
            "--destination", type=Path, default=Path(settings.RUNCODES_STORAGE_ROOT)
        )
        modes = parser.add_mutually_exclusive_group()
        modes.add_argument("--apply", dest="mode", action="store_const", const="apply")
        modes.add_argument(
            "--verify", dest="mode", action="store_const", const="verify"
        )
        parser.set_defaults(mode="plan")

    def handle(self, *args, **options):
        try:
            summary = migrate_archive(
                options["source"],
                options["destination"],
                references(),
                mode=options["mode"],
            )
        except OSError as error:
            raise CommandError(f"Falha de armazenamento: {error}") from error
        self.stdout.write(json.dumps(summary))
