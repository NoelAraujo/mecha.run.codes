from time import monotonic, sleep

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from ...teaching_jobs import prune_jobs, run_next_job


class Command(BaseCommand):
    help = "Process queued teaching exports and regrade requests."

    def add_arguments(self, parser):
        parser.add_argument(
            "--once",
            action="store_true",
            help="Process at most one batch of a queued job.",
        )

    def handle(self, *args, **options):
        if options["once"]:
            run_next_job()
            return

        next_prune = 0
        while True:
            close_old_connections()
            now = monotonic()
            if now >= next_prune:
                prune_jobs()
                next_prune = now + 3600
            if not run_next_job():
                sleep(2)
