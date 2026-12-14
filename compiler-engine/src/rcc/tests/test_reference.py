"""The reference solution runs on its own queue and never touches submissions."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rcc import reference
from rcc.model import Commit, TestCase, TestCaseResult
from rcc.tests.test_prefetch import make_cfg


def make_case(case_id: int, cpu_time: int = 3) -> TestCase:
    return TestCase(
        case_id,
        1,
        1,
        1,
        True,
        True,
        268435456,
        cpu_time,
        0,
        True,
        1024,
        None,
        None,
    )


class FakeQueue:
    def __init__(self, job, cases):
        self.job = job
        self.cases = cases
        self.cancelled = False
        self.published = None
        self.claimed = False
        self.recovered = 0

    async def claim(self):
        if self.claimed:
            return None
        self.claimed = True
        return self.job

    async def recover_stale(self):
        return self.recovered

    async def is_cancelled(self, _run_id):
        return self.cancelled

    async def load_cases(self, _exercise_id):
        return self.cases

    async def load_auxiliary_files(self, _exercise_id):
        return []

    async def publish(self, run_id, payload):
        self.published = (run_id, payload)
        return True


class ReferenceExecutionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.previous_root = os.environ.get("RUNCODES_STORAGE_ROOT")
        os.environ["RUNCODES_STORAGE_ROOT"] = str(self.root)
        (self.root / "reference-files" / "abc").mkdir(parents=True)
        (self.root / "reference-files" / "abc" / "main.py").write_text("print(42)\n")
        self.exec_dir = self.root / "exec"
        self.exec_dir.mkdir()
        self.cfg = make_cfg(
            str(self.exec_dir),
            exec_dir_remote="/remote",
            compilation_error_file="compilation.err",
        )
        for case in (1, 2):
            folder = self.root / "cases" / str(case)
            folder.mkdir(parents=True)
            (folder / "in").write_text("20 22\n")
        self.cases = [make_case(1), make_case(2)]
        self.job = reference.ReferenceJob(
            9, 1, 1, "main.py", "abc/main.py", "", "", "prof@example.com", 1
        )
        self.queue = FakeQueue(self.job, self.cases)

    def tearDown(self):
        if self.previous_root is None:
            os.environ.pop("RUNCODES_STORAGE_ROOT", None)
        else:
            os.environ["RUNCODES_STORAGE_ROOT"] = self.previous_root

    async def test_collects_per_case_comparison_and_weighted_score(self):
        async def fake_run_tests(
            _cfg, _provider, _storage, commit, cases, base, _remote
        ):
            results = []
            for case in cases:
                Path(base, f"{case.id}.output").write_text("42\n")
                Path(base, f"{case.id}.out").write_text("42\n")
                Path(base, f"{case.id}.error").write_text("")
                results.append(
                    TestCaseResult(commit.id, case.id, 0.01, 1, "", output="42\n")
                )
            commit.status = Commit.STATUS_COMPLETED
            return results

        with mock.patch.object(reference, "run_tests", fake_run_tests):
            payload = await reference.execute_run(self.cfg, self.queue, self.job)

        self.assertEqual(payload["status"], "succeeded")
        self.assertEqual(payload["score"], 10.0)
        self.assertEqual(payload["correct_cases"], 2)
        self.assertEqual(len(payload["results"]), 2)
        self.assertEqual(payload["results"][0]["output"], "42\n")
        self.assertEqual(payload["results"][0]["expected"], "42\n")
        self.assertEqual(payload["error"], "")
        # The workspace is removed after the run.
        self.assertEqual(list(self.exec_dir.iterdir()), [])

    async def test_compile_failure_is_reported_without_a_case_verdict(self):
        async def fake_run_tests(
            _cfg, _provider, _storage, commit, _cases, _base, _remote
        ):
            commit.status = Commit.STATUS_ERROR
            commit.compiled_error = "main.py:1: erro de sintaxe"
            return []

        with mock.patch.object(reference, "run_tests", fake_run_tests):
            payload = await reference.execute_run(self.cfg, self.queue, self.job)

        self.assertEqual(payload["status"], "succeeded")
        self.assertEqual(payload["score"], 0)
        self.assertIn("erro de sintaxe", payload["error"])
        self.assertEqual([item["status"] for item in payload["results"]], [None, None])

    async def test_a_long_output_is_marked_as_truncated(self):
        async def fake_run_tests(
            _cfg, _provider, _storage, commit, cases, base, _remote
        ):
            for case in cases:
                Path(base, f"{case.id}.output").write_text(
                    "x" * (reference.OUTPUT_LIMIT + 10)
                )
                Path(base, f"{case.id}.out").write_text("expected\n")
                Path(base, f"{case.id}.error").write_text("")
            commit.status = Commit.STATUS_COMPLETED
            return [
                TestCaseResult(commit.id, case.id, 0.1, 0, "", output="x")
                for case in cases
            ]

        with mock.patch.object(reference, "run_tests", fake_run_tests):
            payload = await reference.execute_run(self.cfg, self.queue, self.job)

        first = payload["results"][0]
        self.assertEqual(len(first["output"]), reference.OUTPUT_LIMIT)
        self.assertTrue(first["truncated"]["output"])

    async def test_cancellation_is_published_as_cancelled(self):
        async def fake_run_tests(*_args, **_kwargs):
            raise reference.ReferenceCancelled

        with mock.patch.object(reference, "run_tests", fake_run_tests):
            done = await reference.process_next(self.cfg, self.queue)

        self.assertTrue(done)
        self.assertEqual(self.queue.published[0], 9)
        self.assertEqual(self.queue.published[1]["status"], "cancelled")
        self.assertIn("cancelada", self.queue.published[1]["error"])

    async def test_claim_publishes_the_result_and_stops_when_queue_is_empty(self):
        async def fake_run_tests(
            _cfg, _provider, _storage, commit, cases, base, _remote
        ):
            results = []
            for case in cases:
                Path(base, f"{case.id}.output").write_text("42\n")
                Path(base, f"{case.id}.out").write_text("42\n")
                Path(base, f"{case.id}.error").write_text("")
                results.append(TestCaseResult(commit.id, case.id, 0.01, 1, ""))
            commit.status = Commit.STATUS_COMPLETED
            return results

        with mock.patch.object(reference, "run_tests", fake_run_tests):
            self.assertTrue(await reference.process_next(self.cfg, self.queue))
            self.assertFalse(await reference.process_next(self.cfg, self.queue))
        self.assertEqual(self.queue.published[1]["status"], "succeeded")
        self.assertEqual(self.queue.published[1]["score"], 10.0)


class ReferenceControllerTests(unittest.IsolatedAsyncioTestCase):
    async def test_recover_stale_requeues_once_and_then_fails(self):
        # The SQL itself runs against PostgreSQL in the homologation script;
        # this covers the decision made for each attempt counter.
        class Cursor:
            def __init__(self):
                self.rowcount = 1

        class Connection:
            def __init__(self):
                self.queries = []

            async def execute(self, query, params=()):
                self.queries.append((query, params))
                return Cursor()

        queue = object.__new__(reference.PostgresReferenceQueue)
        queue._connection = Connection()
        self.assertEqual(await queue.recover_stale(10), 1)
        query, params = queue._connection.queries[0]
        self.assertIn("attempts >= %s", query)
        self.assertEqual(params, (reference.MAX_ATTEMPTS,) * 3 + (10,))
