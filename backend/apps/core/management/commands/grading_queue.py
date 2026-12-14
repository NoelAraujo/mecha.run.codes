from django.core.management.base import BaseCommand, CommandError
from django.db import connection


class Command(BaseCommand):
    help = "List exhausted grading submissions or requeue one after fixing the cause."

    def add_arguments(self, parser):
        parser.add_argument("--requeue", type=int, metavar="SUBMISSION_ID")

    def handle(self, *args, **options):
        submission_id = options["requeue"]
        with connection.cursor() as cursor:
            if submission_id is None:
                cursor.execute(
                    """
                    SELECT id, grading_exhausted_at FROM commits
                    WHERE status = 9 AND grading_exhausted_at IS NOT NULL
                    ORDER BY grading_exhausted_at, id
                    """
                )
                for item_id, exhausted_at in cursor.fetchall():
                    self.stdout.write(f"{item_id}\t{exhausted_at.isoformat()}")
                return

            # The predicate rejects duplicates and active or already resolved work.
            cursor.execute(
                """
                UPDATE commits
                SET status = 0, grading_attempts = 0, grading_exhausted_at = NULL,
                    compilation_started = NULL, compilation_finished = NULL
                WHERE id = %s AND status = 9 AND grading_exhausted_at IS NOT NULL
                    AND grading_lease IS NULL
                """,
                [submission_id],
            )
            if cursor.rowcount != 1:
                raise CommandError("Submission has no exhausted grading attempt.")
        self.stdout.write(f"Requeued submission {submission_id}.")
