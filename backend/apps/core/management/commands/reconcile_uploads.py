import re
from pathlib import Path
from time import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.core.models import LegacySubmission
from apps.core.submissions import lock_attempt

PUBLISHED = re.compile(r"([a-f0-9]{32})-[a-f0-9]{64}\.[a-z0-9.]+", re.ASCII)


class Command(BaseCommand):
    help = "Remove staged uploads and unreferenced web objects older than 24 hours."

    def handle(self, *args, **options):
        commits = Path(settings.RUNCODES_STORAGE_ROOT) / "commits"
        cutoff = time() - 86400
        deleted = 0
        for path in (commits / "web").glob("*"):
            try:
                if path.stat().st_mtime >= cutoff:
                    continue
                match = PUBLISHED.fullmatch(path.name)
                if match:
                    with transaction.atomic():
                        lock_attempt(match.group(1))
                        if LegacySubmission.objects.filter(
                            aws_key=path.relative_to(commits).as_posix()
                        ).exists():
                            continue
                        path.unlink()
                elif path.name.startswith(".pending-"):
                    path.unlink()
                else:
                    continue
                deleted += 1
            except FileNotFoundError:
                continue
        self.stdout.write(f"Removed {deleted} unreferenced uploads.")
