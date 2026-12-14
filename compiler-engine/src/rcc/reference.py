"""Execute a teacher's reference solution on an isolated queue.

The Django web process writes a ``reference_runs`` row and the uploaded file.
This worker claims that row, runs the file against the exercise cases with the
same workspace, image and monitor as an official submission, and publishes the
per-case comparison back into the row.  It never reads or writes ``commits``.
"""

import argparse
import asyncio
import datetime
import json
import logging
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import psycopg

from .config import DEFAULT_LOGGER, Config, EnvConfig
from .engine.common import ensure_directory
from .engine.container import run_tests
from .engine.grading import compute_score
from .engine.workspace import (
    cleanup_tests,
    copy_source_files,
    copy_test_case_files,
    create_container_cfg_file,
    download_commit_file,
    policy_violation,
    prepare_output_file,
)
from .model import Commit, TestCase, TestCaseResult
from .provider.data import DataProvider
from .provider.storage.local import LocalStorage

OUTPUT_LIMIT = 8192
ERROR_LIMIT = 4096
MAX_ATTEMPTS = 2
STALE_SECONDS = int(os.environ.get("RUNCODES_REFERENCE_LEASE_SECONDS", "900"))


class ReferenceCancelled(RuntimeError):
    pass


@dataclass
class ReferenceJob:
    id: int
    exercise_id: int
    real_exercise_id: int
    filename: str
    storage_key: str
    language: str
    entry_point: str
    requested_by: str
    attempts: int


def _read(path: str, limit: int) -> tuple[str, bool]:
    try:
        with open(path, "rb") as stream:
            data = stream.read(limit + 1)
    except OSError:
        return "", False
    truncated = len(data) > limit
    return data[:limit].decode("utf-8", errors="replace"), truncated


class ReferenceStorage(LocalStorage):
    """Reads the uploaded reference file and the ordinary case files."""

    def fetch_commit_file(self, commit: Commit, destination: str) -> None:
        source = self.root / "reference-files" / commit.aws_key
        if not source.is_file():
            raise FileNotFoundError(source)
        shutil.copyfile(source, destination)


class PostgresReferenceQueue:
    def __init__(self, cfg: Config) -> None:
        db = cast(dict[str, object], cfg.db)
        self._conninfo = psycopg.conninfo.make_conninfo(
            host=cast(str, db["host"]),
            port=cast(int, db["port"]),
            dbname=cast(str, db["name"]),
            user=cast(str, db["username"]),
            password=cast(str, db["password"]),
        )
        self._connection: psycopg.AsyncConnection | None = None

    async def open(self) -> None:
        self._connection = await psycopg.AsyncConnection.connect(
            self._conninfo, autocommit=True
        )

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None

    def connection(self) -> psycopg.AsyncConnection:
        if self._connection is None:
            raise RuntimeError("reference queue is not open")
        return self._connection

    async def recover_stale(self, seconds: int = STALE_SECONDS) -> int:
        cursor = await self.connection().execute(
            """UPDATE reference_runs
               SET status = CASE WHEN attempts >= %s THEN 'failed' ELSE 'queued' END,
                   error = CASE WHEN attempts >= %s
                                THEN 'A execução foi interrompida e esgotou as tentativas.'
                                ELSE 'A execução anterior foi interrompida; repetindo.' END,
                   finished_at = CASE WHEN attempts >= %s
                                      THEN clock_timestamp() ELSE NULL END
               WHERE status = 'running'
                 AND started_at < clock_timestamp() - make_interval(secs => %s)""",
            (MAX_ATTEMPTS, MAX_ATTEMPTS, MAX_ATTEMPTS, seconds),
        )
        return cursor.rowcount

    async def claim(self) -> ReferenceJob | None:
        row = await (
            await self.connection().execute(
                """WITH candidate AS (
                       SELECT id FROM reference_runs
                       WHERE status = 'queued'
                       ORDER BY id
                       LIMIT 1
                       FOR UPDATE SKIP LOCKED
                   )
                   UPDATE reference_runs AS run
                   SET status = 'running', started_at = clock_timestamp(),
                       attempts = attempts + 1
                   FROM candidate
                   WHERE run.id = candidate.id
                   RETURNING run.id, run.exercise_id, run.filename,
                             run.storage_key, run.language, run.entry_point,
                             run.requested_by, run.attempts,
                             (SELECT CASE WHEN exe.ghost THEN exe.real_id
                                          ELSE exe.id END
                              FROM exercises AS exe
                              WHERE exe.id = run.exercise_id)"""
            )
        ).fetchone()
        if row is None:
            return None
        return ReferenceJob(
            row[0],
            row[1],
            row[8] if row[8] is not None else row[1],
            row[2],
            row[3],
            row[4] or "",
            row[5] or "",
            row[6],
            row[7],
        )

    async def is_cancelled(self, run_id: int) -> bool:
        row = await (
            await self.connection().execute(
                "SELECT cancel_requested OR status = 'cancelled'"
                " FROM reference_runs WHERE id = %s",
                (run_id,),
            )
        ).fetchone()
        return bool(row and row[0])

    async def publish(self, run_id: int, payload: dict[str, object]) -> bool:
        cursor = await self.connection().execute(
            """UPDATE reference_runs
               SET status = %s, checked_cases = %s, correct_cases = %s,
                   score = %s, results = %s::jsonb, error = %s,
                   finished_at = clock_timestamp()
               WHERE id = %s AND status = 'running' AND cancel_requested = FALSE""",
            (
                payload["status"],
                payload["checked_cases"],
                payload["correct_cases"],
                payload["score"],
                json.dumps(payload["results"], ensure_ascii=False),
                payload["error"],
                run_id,
            ),
        )
        if cursor.rowcount == 1:
            return True
        await self.connection().execute(
            """UPDATE reference_runs
               SET status = 'cancelled', finished_at = clock_timestamp(),
                   error = 'Execução cancelada pelo professor.'
               WHERE id = %s AND status IN ('running', 'queued')""",
            (run_id,),
        )
        return False

    async def load_cases(self, exercise_id: int) -> list[TestCase]:
        cases: list[TestCase] = []
        cursor = await self.connection().execute(
            """SELECT id, exercise_id, input_type, output_type, show_input,
                      show_expected_output, maxmemsize, cputime, stacksize,
                      show_user_output, file_size, abs_error, last_update,
                      input, output
               FROM exercise_cases WHERE exercise_id = %s ORDER BY id""",
            (exercise_id,),
        )
        async for row in cursor:
            cases.append(
                TestCase(
                    row[0],
                    row[1],
                    row[2],
                    row[3],
                    row[4],
                    row[5],
                    row[6],
                    row[7],
                    row[8],
                    row[9],
                    row[10],
                    row[11],
                    row[12],
                    input_filename=row[13] if row[2] == 2 else None,
                    output_filename=row[14] if row[3] == 4 else None,
                )
            )
        if cases:
            files = await self.connection().execute(
                "SELECT exercise_case_id, path FROM exercise_case_files"
                " WHERE exercise_case_id = ANY(%s)",
                ([case.id for case in cases],),
            )
            by_case: dict[int, list[str]] = {}
            async for case_id, path in files:
                by_case.setdefault(case_id, []).append(path)
            for case in cases:
                case.files = by_case.get(case.id, [])
        return cases

    async def load_auxiliary_files(self, exercise_id: int) -> list[str]:
        cursor = await self.connection().execute(
            "SELECT path FROM compilation_files WHERE exercise_id = %s ORDER BY id",
            (exercise_id,),
        )
        return [row[0] for row in await cursor.fetchall()]


class ReferenceProvider(DataProvider):
    def __init__(
        self,
        queue: PostgresReferenceQueue,
        job: ReferenceJob,
        cases: list[TestCase],
        auxiliary: list[str],
    ) -> None:
        self.queue = queue
        self.job = job
        self.cases = cases
        self.auxiliary = auxiliary

    async def update_commit(self, commit: Commit) -> None:
        if await self.queue.is_cancelled(self.job.id):
            raise ReferenceCancelled

    async def fetch_test_cases(self, _commit: Commit) -> list[TestCase]:
        return self.cases

    async def delete_commit_test_results(self, _commit: Commit) -> None:
        return None

    async def fetch_exercise_files(self, _commit: Commit) -> list[str]:
        return self.auxiliary

    async def fetch_zip_profile(self, _commit: Commit):
        return self.job.language or None, self.job.entry_point or None, None

    async def pin_zip_image(self, _commit: Commit, _image: str) -> None:
        return None

    async def store_commit_test_results(self, *_args, **_kwargs) -> None:
        return None


def collect_results(
    cfg: Config, commit: Commit, cases: list[TestCase], base_dir: str
) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for case in cases:
        observed, observed_cut = _read(
            os.path.join(base_dir, f"{case.id}.output"), OUTPUT_LIMIT
        )
        expected, expected_cut = _read(
            os.path.join(base_dir, f"{case.id}.out"), OUTPUT_LIMIT
        )
        stderr, stderr_cut = _read(
            os.path.join(base_dir, f"{case.id}.error"), ERROR_LIMIT
        )
        result = commit.results.get(case.id) if hasattr(commit, "results") else None
        results.append(
            {
                "case_id": case.id,
                "status": result.status if result else None,
                "signal": result.status_message if result else "",
                "cpu_time": result.cpu_time if result else None,
                "output_type": case.output_type,
                "output": observed,
                "expected": expected,
                "stderr": stderr,
                "truncated": {
                    "output": observed_cut,
                    "expected": expected_cut,
                    "stderr": stderr_cut,
                },
            }
        )
    return results


async def execute_run(
    cfg: Config,
    queue: PostgresReferenceQueue,
    job: ReferenceJob,
) -> dict[str, object]:
    storage = ReferenceStorage(Path(os.environ["RUNCODES_STORAGE_ROOT"]))
    cases = await queue.load_cases(job.real_exercise_id)
    auxiliary = await queue.load_auxiliary_files(job.real_exercise_id)
    provider = ReferenceProvider(queue, job, cases, auxiliary)
    commit = Commit(
        job.id,
        job.requested_by,
        job.exercise_id,
        job.real_exercise_id,
        Commit.STATUS_PROCESSING,
        "",
        0,
        0.0,
        False,
        "",
        datetime.datetime.now(tz=datetime.UTC),
        None,
        None,
        None,
        "",
        None,
        job.storage_key,
        job.exercise_id,
        job.real_exercise_id,
        0,
        job.filename,
    )
    workspace = tempfile.mkdtemp(prefix=f"reference_{job.id}_", dir=str(cfg.exec_dir))
    base_dir = os.path.join(workspace, "work")
    remote_dir = os.path.join(
        str(cfg.exec_dir_remote), os.path.basename(workspace), "work"
    )
    ensure_directory(base_dir)
    try:
        await download_commit_file(cfg, storage, commit, base_dir)
        await copy_source_files(
            cfg, provider, storage, commit, base_dir, asyncio.Semaphore(1)
        )
        await copy_test_case_files(storage, cases, base_dir, asyncio.Semaphore(1))
        create_container_cfg_file(cfg, commit, cases, base_dir)
        if message := policy_violation(cfg, commit, cases, base_dir):
            return {
                "status": "failed",
                "checked_cases": len(cases),
                "correct_cases": 0,
                "score": 0,
                "results": [],
                "error": message,
            }
        commit.results = {}
        results: list[TestCaseResult] = []
        try:
            results = await run_tests(
                cfg, provider, storage, commit, cases, base_dir, remote_dir
            )
        except ReferenceCancelled:
            raise
        except Exception as error:  # noqa: BLE001
            return {
                "status": "failed",
                "checked_cases": len(cases),
                "correct_cases": 0,
                "score": 0,
                "results": [],
                "error": f"Falha ao executar a referência: {error}"[:ERROR_LIMIT],
            }
        commit.results = {result.test_case_id: result for result in results}
        compute_score(commit, cases, results)
        payload_results = collect_results(cfg, commit, cases, base_dir)
        prepare_output_file(cfg, commit, base_dir)
        error = ""
        if commit.status == Commit.STATUS_ERROR:
            error = (commit.compiled_error or "A compilação da referência falhou.")[
                :ERROR_LIMIT
            ]
        elif payload_results:
            for item in payload_results:
                if item["stderr"]:
                    error = f"Erro de execução: {item['stderr']}"[:ERROR_LIMIT]
                    break
        return {
            "status": "succeeded",
            "checked_cases": len(cases),
            "correct_cases": commit.corrects,
            "score": commit.score,
            "results": payload_results,
            "error": error,
        }
    finally:
        cleanup_tests(workspace)


async def process_next(cfg: Config, queue: PostgresReferenceQueue) -> bool:
    job = await queue.claim()
    if job is None:
        return False
    try:
        try:
            payload = await execute_run(cfg, queue, job)
        except ReferenceCancelled:
            await queue.publish(
                job.id,
                {
                    "status": "cancelled",
                    "checked_cases": 0,
                    "correct_cases": 0,
                    "score": 0,
                    "results": [],
                    "error": "Execução cancelada pelo professor.",
                },
            )
            return True
        await queue.publish(job.id, payload)
    except Exception as error:
        logging.getLogger(DEFAULT_LOGGER).exception(
            "Reference run %s failed unexpectedly", job.id
        )
        await queue.publish(
            job.id,
            {
                "status": "failed",
                "checked_cases": 0,
                "correct_cases": 0,
                "score": 0,
                "results": [],
                "error": f"Falha interna: {error}"[:ERROR_LIMIT],
            },
        )
    return True


async def worker_loop(cfg: Config, queue: PostgresReferenceQueue, once: bool) -> None:
    await queue.open()
    try:
        while True:
            await queue.recover_stale()
            done = await process_next(cfg, queue)
            if once:
                return
            if not done:
                await asyncio.sleep(2)
    finally:
        await queue.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Reference solution worker")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    cfg = EnvConfig()
    queue = PostgresReferenceQueue(cfg)
    try:
        asyncio.run(worker_loop(cfg, queue, args.once))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
