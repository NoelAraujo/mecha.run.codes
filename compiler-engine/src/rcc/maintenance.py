"""Remove old grading workspaces that no longer belong to a live attempt."""

import argparse
import re
import shutil
from contextlib import closing
from pathlib import Path
from time import time
from uuid import UUID

import docker
import psycopg

from .config import EnvConfig

WORKSPACE = re.compile(r"commit_([0-9]+)_([0-9a-f]{32})")
WORKSPACE_LABEL = "org.runcodes.grading.workspace"


def cleanup(cfg: EnvConfig, minimum_age_hours: int = 24, apply: bool = False) -> int:
    db = cfg.db
    local = Path(str(cfg.exec_dir)).resolve()
    remote = Path(str(cfg.exec_dir_remote))
    cutoff = time() - minimum_age_hours * 3600
    deleted = 0

    with (
        psycopg.connect(
            host=db["host"],
            port=db["port"],
            dbname=db["name"],
            user=db["username"],
            password=db["password"],
            autocommit=True,
        ) as connection,
        closing(docker.from_env()) as client,
    ):
        for path in local.iterdir():
            match = WORKSPACE.fullmatch(path.name)
            if not match or path.is_symlink() or not path.is_dir():
                continue
            if path.stat().st_mtime >= cutoff:
                continue
            submission_id, token = match.groups()
            active = connection.execute(
                "SELECT 1 FROM commits WHERE id = %s AND grading_lease = %s",
                (int(submission_id), UUID(hex=token)),
            ).fetchone()
            # Each workspace has a unique token. Once replaced it can never be
            # acquired again. Keep even expired leases until recovery clears them.
            if active:
                continue
            print(path.name)
            if apply:
                for runner in client.containers.list(
                    all=True,
                    filters={"label": f"{WORKSPACE_LABEL}={remote / path.name}"},
                ):
                    runner.remove(force=True)
                shutil.rmtree(path)
                deleted += 1
    return deleted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--min-age-hours", type=int, default=24)
    args = parser.parse_args()
    if args.min_age_hours < 1:
        parser.error("--min-age-hours must be at least 1")
    deleted = cleanup(EnvConfig(), args.min_age_hours, args.apply)
    print(f"Removed {deleted} grading workspaces.")


if __name__ == "__main__":
    main()
