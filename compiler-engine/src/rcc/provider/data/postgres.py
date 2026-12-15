import asyncio
import base64
import datetime
import json
import logging
from typing import cast, override
from uuid import uuid4

import psycopg
import psycopg.conninfo
from psycopg_pool import AsyncConnectionPool

from ...config import Config, get_concurrency
from ...languages import language_from_extension
from ...model import Commit, TestCase, TestCaseResult
from .data_provider import DataProvider

# Return a failed or expired attempt to the queue, or flag it for an operator.
RESET_GRADING_SQL = """
UPDATE commits
SET status = CASE WHEN grading_attempts >= %s THEN 9 ELSE 0 END,
    grading_exhausted_at = CASE WHEN grading_attempts >= %s THEN clock_timestamp() END,
    grading_attempts = CASE WHEN grading_attempts >= %s THEN 0 ELSE grading_attempts END,
    grading_lease = NULL, grading_expires_at = NULL, compilation_started = NULL
"""
RECOVER_EXPIRED_SQL = (
    RESET_GRADING_SQL
    + """
WHERE grading_lease IS NOT NULL AND grading_expires_at <= clock_timestamp()
"""
)
RELEASE_LEASE_SQL = (
    RESET_GRADING_SQL
    + """
WHERE id = %s AND grading_lease = %s AND grading_expires_at > clock_timestamp()
"""
)
MAX_GRADING_ATTEMPTS = 3
SUBMISSIONS_NOTIFY_CHANNEL = "runcodes_submissions"
TERMINAL_STATES = {4, 5, 6, 9}


class LostGradingLease(RuntimeError):
    pass


def apply_case_weights(
    test_cases: list[TestCase], weights_by_case: dict[object, int]
) -> None:
    """Apply persisted manual weights onto fetched test cases."""
    for test_case in test_cases:
        weight = weights_by_case.get(test_case.id)
        if weight is not None and weight >= 0:
            test_case.weight = int(weight)


class Postgres(DataProvider):
    """PostgreSQL data provider backed by a shared async connection pool.

    Every method draws a connection from a single
    `psycopg_pool.AsyncConnectionPool`, created lazily by :meth:`open` and
    released by :meth:`close`.

    One pool serves the whole (single-process) compiler: it is opened once
    before the consumers start pulling and closed on shutdown.
    """

    _conninfo: str
    _pool_min_size: int
    _pool_max_size: int
    _pool_timeout: float
    _pool: AsyncConnectionPool[psycopg.AsyncConnection] | None

    def __init__(self, cfg: Config) -> None:
        db = cast(dict[str, object], cfg.db)
        zone = db.get("timezone")
        options = {"options": f"-c timezone={zone}"} if zone else {}
        self._conninfo = psycopg.conninfo.make_conninfo(
            host=cast(str, db["host"]),
            port=cast(int, db["port"]),
            dbname=cast(str, db["name"]),
            user=cast(str, db["username"]),
            password=cast(str, db["password"]),
            **options,
        )
        # Pool sizing: a commit holds a pooled connection only for short DB
        # bursts (one transaction per provider call), so one connection per
        # in-flight commit is enough for the steady state. When
        # ``pool_max_size`` is not configured explicitly it is derived from
        # the in-flight concurrency as ``concurrency + 2`` (clamped to at
        # least ``pool_min_size``); the +2 margin covers transient overlap
        # between a finishing commit and the next one starting. An explicit
        # ``pool_max_size`` always wins.
        self._pool_min_size = int(str(db.get("pool_min_size", 1)))
        explicit_max_size = db.get("pool_max_size")
        if explicit_max_size is None:
            self._pool_max_size = max(get_concurrency(cfg) + 2, self._pool_min_size)
        else:
            self._pool_max_size = int(str(explicit_max_size))
        self._pool_timeout = float(str(db.get("pool_timeout", 30.0)))
        self._lease_seconds = int(str(cfg.get("lease_seconds", 0)))
        if self._lease_seconds < 0:
            raise ValueError("lease_seconds must be nonnegative")
        self._pool = None

    @property
    def pool_min_size(self) -> int:
        """Configured minimum pool size (read-only)."""
        return self._pool_min_size

    @property
    def pool_max_size(self) -> int:
        """Configured maximum pool size (derived from concurrency if unset)."""
        return self._pool_max_size

    @property
    def is_open(self) -> bool:
        """Whether the connection pool has been opened."""
        return self._pool is not None

    @override
    async def open(self) -> None:
        """Create and open the connection pool. Idempotent.

        The pool is opened with ``wait=False``: connections are established
        lazily by the pool's background tasks, so a database that is not up
        yet at startup does not crash the process — calls simply wait (up to
        ``pool_timeout`` seconds) for a connection and fail individually,
        preserving the self-healing behaviour of the previous per-call
        connect pattern.
        """
        if self._pool is not None:
            return
        pool: AsyncConnectionPool[psycopg.AsyncConnection] = AsyncConnectionPool(
            conninfo=self._conninfo,
            min_size=self._pool_min_size,
            max_size=self._pool_max_size,
            timeout=self._pool_timeout,
            configure=self.configure_connection,
            open=False,
        )
        self._pool = pool
        try:
            await pool.open(wait=False)
        except Exception:
            self._pool = None
            raise

    @override
    async def listen_for_commits(
        self, wake_event: asyncio.Event, logger: logging.Logger
    ) -> None:
        """Maintain a dedicated PostgreSQL LISTEN connection for instant wakeup."""
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(
                    self._conninfo, autocommit=True
                ) as conn:
                    async with conn.cursor() as cursor:
                        await cursor.execute(f"LISTEN {SUBMISSIONS_NOTIFY_CHANNEL}")
                    logger.info(
                        f"Listening on PostgreSQL channel '{SUBMISSIONS_NOTIFY_CHANNEL}'"
                    )
                    wake_event.set()
                    async for _notify in conn.notifies():
                        wake_event.set()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    f"PostgreSQL LISTEN interrupted ({exc}); falling back to polling and retrying"
                )
                await asyncio.sleep(2.0)

    @override
    async def close(self) -> None:
        """Close the connection pool, releasing every pooled connection."""
        pool, self._pool = self._pool, None
        if pool is not None:
            await pool.close()

    @staticmethod
    async def configure_connection(conn: psycopg.AsyncConnection) -> None:
        # psycopg3 starts an implicit transaction on the first statement, and
        # `async with pool.connection()` commits it on clean exit and rolls
        # it back on error. Keep autocommit off so that this matches the
        # semantics of the old psycopg2 `with connection:` blocks: each
        # provider call is a single transaction.
        # NOTE: on async connections `autocommit` is a read-only property;
        # it must be toggled through the awaitable `set_autocommit()` method.
        await conn.set_autocommit(False)

    def _acquire(self) -> AsyncConnectionPool[psycopg.AsyncConnection]:
        if self._pool is None:
            raise RuntimeError(
                "Database connection pool is not open; call open() first"
            )
        return self._pool

    @staticmethod
    def commit_from_row(row: tuple[object, ...]) -> Commit:
        real_exercise_id = row[18] if row[17] else row[2]
        aws_key = cast(str, row[15])
        slash_index = aws_key.rfind("/")
        fname = aws_key[slash_index + 1 :]
        c = Commit(
            cast(int, row[0]),  # id
            cast(str, row[1]),  # user_email
            cast(int, row[2]),  # exercise_id
            cast(int, real_exercise_id),  # real_exercise_id
            cast(int, row[3]),  # status
            cast(str, row[4]),  # hash
            cast(int, row[5]),  # corrects
            cast(float, row[6]),  # score
            cast(bool, row[7]),  # compiled
            cast(str, row[8]),  # compiled_message
            cast(datetime.datetime, row[9]),  # commit_time
            cast(datetime.datetime | None, row[10]),  # compilation_started
            cast(datetime.datetime | None, row[11]),  # compilation_finished
            cast(str | int | None, row[12]),  # compiled_signal
            cast(str, row[13]),  # compiled_error
            cast(str, row[14]),  # ip
            aws_key,  # aws_key
            cast(int, row[16]),  # offering_id
            cast(int, row[20]),  # real_offering_id
            cast(int, row[19]),  # course_id
            fname,
        )
        return c

    @override
    async def fetch_commits_in_queue(self) -> list[Commit]:
        query = (
            "SELECT com.id"
            "     , usr.email"
            "     , com.exercise_id"
            "     , com.status"
            "     , com.hash"
            "     , com.corrects"
            "     , com.score"
            "     , com.compiled"
            "     , com.compiled_message"
            "     , com.commit_time"
            "     , com.compilation_started"
            "     , com.compilation_finished"
            "     , com.compiled_signal"
            "     , com.compiled_error"
            "     , com.ip"
            "     , com.aws_key"
            "     , exe.offering_id"
            "     , exe.ghost"
            "     , exe.real_id AS real_exercise_id"
            "     , off.course_id"
            "     , CASE"
            "       WHEN exe.ghost=FALSE THEN exe.offering_id"
            "       ELSE (SELECT exe2.offering_id"
            "             FROM exercises AS exe2"
            "             WHERE exe2.id = exe.REAL_ID)"
            "       END AS real_offering_id"
            " FROM commits AS com,"
            "      users AS usr,"
            "      exercises AS exe,"
            "      offerings AS off"
            " WHERE exe.offering_id = off.id"
            "   AND com.exercise_id = exe.id"
            "   AND com.user_id = usr.id"
            "   AND status = %s"
            " ORDER BY com.commit_time ASC, com.id ASC"
        )

        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            if self._lease_seconds:
                await cursor.execute(RECOVER_EXPIRED_SQL, (MAX_GRADING_ATTEMPTS,) * 3)
            _ = await cursor.execute(query, (Commit.STATUS_IN_QUEUE,))
            commits: list[Commit] = []
            async for row in cursor:
                commits.append(Postgres.commit_from_row(row))

        for commit in commits:
            if commit.fname is not None:
                commit.language = language_from_extension(commit.fname)
        return commits

    @override
    async def update_commit(self, commit: Commit) -> None:
        if commit.grading_lease and commit.status == Commit.STATUS_INTERNAL_ERROR:
            await self.release_commit(commit)
            return
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            await self._guard_lease(cursor, commit)
            await self._update_commit(cursor, commit)

    async def _guard_lease(self, cursor: psycopg.AsyncCursor, commit: Commit) -> None:
        if not commit.grading_lease:
            return
        await cursor.execute(
            """SELECT id FROM commits WHERE id = %s AND grading_lease = %s
               AND grading_expires_at > clock_timestamp()
               AND status IN (1, 2, 10, 11) FOR UPDATE""",
            (commit.id, commit.grading_lease),
        )
        if cursor.rowcount != 1:
            raise LostGradingLease(f"Grading lease expired for submission {commit.id}")

    async def _update_commit(self, cursor: psycopg.AsyncCursor, commit: Commit) -> None:
        query = (
            "UPDATE commits SET"
            " exercise_id = %s,"
            " status = %s,"
            " hash = %s,"
            " corrects = %s,"
            " score = %s,"
            " compiled = %s,"
            " compiled_message = %s,"
            " commit_time = %s,"
            " compilation_started = %s,"
            " compilation_finished = %s,"
            " compiled_signal = %s,"
            " compiled_error = %s"
            " WHERE id = %s"
        )

        compiled_message = (commit.compiled_message or "").encode("utf8")
        compiled_message = base64.b64encode(compiled_message).decode("utf8")

        compiled_error = (commit.compiled_error or "").encode("utf8")
        compiled_error = base64.b64encode(compiled_error).decode("utf8")

        data = (
            commit.exercise_id,
            commit.status,
            commit.commit_hash,
            commit.corrects,
            commit.score,
            commit.is_compiled,
            compiled_message,  # encoded
            commit.commit_time,
            commit.compilation_started_time,
            commit.compilation_finished_time,
            commit.compiled_signal,
            compiled_error,  # encoded
            commit.id,
        )
        await cursor.execute(query, data)
        if commit.grading_lease and commit.status in TERMINAL_STATES:
            await cursor.execute(
                """UPDATE commits SET grading_lease = NULL, grading_expires_at = NULL,
                   grading_attempts = 0 WHERE id = %s""",
                (commit.id,),
            )

    @override
    async def store_commit_test_results(
        self, commit: Commit, test_results: list[TestCaseResult]
    ) -> None:
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            await self._guard_lease(cursor, commit)
            await self._insert_results(cursor, commit, test_results)

    @override
    async def publish_results(
        self, commit: Commit, test_results: list[TestCaseResult]
    ) -> None:
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            await self._guard_lease(cursor, commit)
            await self._insert_results(cursor, commit, test_results)
            await self._update_commit(cursor, commit)
            await self._insert_execution(cursor, commit)

    async def _insert_results(
        self,
        cursor: psycopg.AsyncCursor,
        commit: Commit,
        test_results: list[TestCaseResult],
    ) -> None:
        query = (
            "INSERT INTO commits_exercise_cases(commit_id"
            "                                 , exercise_case_id"
            "                                 , cputime"
            "                                 , memused"
            "                                 , output"
            "                                 , output_type"
            "                                 , status"
            "                                 , status_message"
            "                                 , error)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
        )
        for test_case_result in test_results:
            data = (
                commit.id,
                test_case_result.test_case_id,
                test_case_result.cpu_time,
                test_case_result.mem_used,
                test_case_result.output,
                test_case_result.output_type,
                test_case_result.status,
                test_case_result.status_message,
                test_case_result.error,
            )
            _ = await cursor.execute(query, data)

    async def _insert_execution(
        self, cursor: psycopg.AsyncCursor, commit: Commit
    ) -> None:
        if not commit.executor:
            return
        metadata = commit.executor_metadata or {}
        if commit.executor == "docker":
            runtime = str(metadata.get("image") or "")
        else:
            runtime = (
                f"node {metadata.get('node', '?')} / unkernel "
                f"{metadata.get('sdk', '?')} / disk "
                f"{str(metadata.get('disk_sha256') or '?')[:12]}"
            )
        await cursor.execute(
            """INSERT INTO grading_executions
               (submission_id, executor, runtime, metadata, created_at)
               VALUES (%s, %s, %s, %s::jsonb, clock_timestamp())""",
            (
                commit.id,
                commit.executor,
                runtime[:255],
                json.dumps(metadata, ensure_ascii=False),
            ),
        )

    @override
    async def delete_commit_test_results(self, commit: Commit) -> None:
        query = "DELETE FROM commits_exercise_cases WHERE commit_id = %s"
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            await self._guard_lease(cursor, commit)
            _ = await cursor.execute(query, (commit.id,))

    @override
    async def claim_commit(self, commit: Commit) -> bool:
        """Atomically mark an ``STATUS_IN_QUEUE`` commit as PROCESSING.

        The poller can enqueue the same commit more than once (a commit
        stays IN_QUEUE until a worker takes it, e.g. while it waits in the
        bounded task queue), so several workers may pull copies of it. The
        conditional UPDATE makes the claim exclusive: exactly one worker
        flips the status and gets ``True``; every other copy's update
        matches zero rows and gets ``False``. ``compilation_started``
        is set here so a PROCESSING row is never observed without a start
        time (the worker later refreshes it with the same meaning).
        """
        if self._lease_seconds:
            token = uuid4()
            async with self._acquire().connection() as conn, conn.cursor() as cursor:
                await cursor.execute(
                    """UPDATE commits SET status = 11, compilation_started = LOCALTIMESTAMP,
                       grading_lease = %s, grading_attempts = grading_attempts + 1,
                       grading_exhausted_at = NULL,
                       grading_expires_at = clock_timestamp() + %s * interval '1 second'
                       WHERE id = %s AND status = 0 AND grading_lease IS NULL""",
                    (token, self._lease_seconds, commit.id),
                )
                if cursor.rowcount != 1:
                    return False
            commit.grading_lease = token
            return True
        query = (
            "UPDATE commits"
            " SET status = %s, compilation_started = %s"
            " WHERE id = %s AND status = %s"
        )
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            _ = await cursor.execute(
                query,
                (
                    Commit.STATUS_PROCESSING,
                    datetime.datetime.now(tz=datetime.UTC),
                    commit.id,
                    Commit.STATUS_IN_QUEUE,
                ),
            )
            return cursor.rowcount == 1

    @override
    async def release_commit(self, commit: Commit) -> None:
        """Return a claimed commit to the queue (PROCESSING -> IN_QUEUE).

        Only called by the worker that holds the claim, after a retryable
        failure. The status guard keeps a stale release from clobbering a
        final status written in the meantime; the start time is cleared so
        the row is restored to the same state as a fresh queue entry.
        """
        if commit.grading_lease:
            async with self._acquire().connection() as conn, conn.cursor() as cursor:
                await cursor.execute(
                    RELEASE_LEASE_SQL,
                    (MAX_GRADING_ATTEMPTS,) * 3 + (commit.id, commit.grading_lease),
                )
            return
        query = (
            "UPDATE commits"
            " SET status = %s, compilation_started = NULL"
            " WHERE id = %s AND status = %s"
        )
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            _ = await cursor.execute(
                query,
                (Commit.STATUS_IN_QUEUE, commit.id, Commit.STATUS_PROCESSING),
            )

    @override
    async def fetch_exercise_files(self, commit: Commit) -> list[str]:
        query = "SELECT path FROM compilation_files WHERE exercise_id = %s"
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            _ = await cursor.execute(query, (commit.real_exercise_id,))
            return [cast(str, row[0]) async for row in cursor]

    @override
    async def fetch_zip_profile(
        self, commit: Commit
    ) -> tuple[str | None, str | None, str | None]:
        query = """
            SELECT COALESCE(snapshot.language, profile.language),
                   COALESCE(snapshot.entry_point, profile.entry_point),
                   snapshot.image_reference
            FROM commits AS c
            LEFT JOIN zip_submission_profiles AS snapshot ON snapshot.submission_id = c.id
            LEFT JOIN exercise_zip_profiles AS profile ON profile.exercise_id = %s
            WHERE c.id = %s
        """
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            _ = await cursor.execute(query, (commit.real_exercise_id, commit.id))
            row = await cursor.fetchone()
        if row is None:
            return None, None, None
        return (
            cast(str | None, row[0]),
            cast(str | None, row[1]) or None,
            cast(str | None, row[2]),
        )

    @override
    async def pin_zip_image(self, commit: Commit, reference: str) -> None:
        query = """
            INSERT INTO zip_submission_profiles AS snapshot
                (submission_id, language, entry_point, image_reference)
            SELECT id, %s, %s, %s FROM commits
            WHERE id = %s AND (
                (grading_lease IS NULL AND %s::uuid IS NULL)
                OR (grading_lease = %s AND grading_expires_at > clock_timestamp())
            )
            FOR UPDATE
            ON CONFLICT (submission_id) DO UPDATE
                SET image_reference = EXCLUDED.image_reference,
                    language = EXCLUDED.language,
                    entry_point = EXCLUDED.entry_point
                WHERE snapshot.image_reference IS NULL
                   OR snapshot.image_reference = EXCLUDED.image_reference
        """
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            _ = await cursor.execute(
                query,
                (
                    commit.zip_language,
                    commit.entry_point or "",
                    reference,
                    commit.id,
                    commit.grading_lease,
                    commit.grading_lease,
                ),
            )
            if cursor.rowcount != 1:
                raise LostGradingLease(
                    f"Could not pin the image for submission {commit.id}"
                )

    @staticmethod
    def test_case_from_row(row: tuple[object, ...]) -> TestCase:
        t = TestCase(
            cast(int, row[0]),
            cast(int, row[1]),
            cast(int, row[2]),
            cast(int, row[3]),
            cast(bool, row[4]),
            cast(bool, row[5]),
            cast(int, row[6]),
            cast(int, row[7]),
            cast(int, row[8]),
            cast(bool, row[9]),
            cast(int, row[10]),
            cast(float | None, row[11]),
            row[12],
            input_filename=cast(str | None, row[13]) if row[2] == 2 else None,
            output_filename=cast(str | None, row[14]) if row[3] == 4 else None,
        )
        if len(row) > 15 and row[15] is not None:
            weight = cast(int, row[15])
            if weight >= 0:
                t.weight = int(weight)
        return t

    @override
    async def fetch_test_cases(self, commit: Commit) -> list[TestCase]:
        query = (
            "SELECT ec.id"
            "     , ec.exercise_id"
            "     , ec.input_type"
            "     , ec.output_type"
            "     , ec.show_input"
            "     , ec.show_expected_output"
            "     , ec.maxmemsize"
            "     , ec.cputime"
            "     , ec.stacksize"
            "     , ec.show_user_output"
            "     , ec.file_size"
            "     , ec.abs_error"
            "     , ec.last_update"
            "     , ec.input"
            "     , ec.output"
            "     , COALESCE(ecw.weight, 1)"
            " FROM exercise_cases AS ec"
            " LEFT JOIN exercise_case_weights AS ecw"
            "   ON ecw.exercise_case_id = ec.id"
            " WHERE ec.exercise_id = %s"
            " ORDER BY ec.id"
        )
        # One batched query for every test case's files instead of one query
        # per test case. psycopg3 adapts the list of ids to a Postgres array
        # for ``= ANY(%s)``. Rows are attributed to their case by
        # ``exercise_case_id``.
        files_query = (
            "SELECT exercise_case_id, path"
            " FROM exercise_case_files"
            " WHERE exercise_case_id = ANY(%s)"
        )
        async with self._acquire().connection() as conn, conn.cursor() as cursor:
            # Fetch test case metadata (with optional manual weights via LEFT JOIN)
            _ = await cursor.execute(query, (commit.real_exercise_id,))
            test_cases: list[TestCase] = []
            async for row in cursor:
                test_cases.append(Postgres.test_case_from_row(row))
            # Fetch the list of files of every test case in a single round
            # trip (skipped when the exercise has no test cases: an empty
            # array would be a pointless round trip).
            if test_cases:
                _ = await cursor.execute(
                    files_query, ([test_case.id for test_case in test_cases],)
                )
                files_by_case: dict[object, list[str]] = {}
                async for row in cursor:
                    files_by_case.setdefault(cast(object, row[0]), []).append(
                        cast(str, row[1])
                    )
                for test_case in test_cases:
                    test_case.files = files_by_case.get(test_case.id, [])
            return test_cases
