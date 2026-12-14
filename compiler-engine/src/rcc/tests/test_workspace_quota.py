"""Bounds on the writable workspace, independent of per-file monitor limits."""

import datetime
import os
import tempfile
import unittest
from pathlib import Path

from rcc.engine.pipeline import _store_results
from rcc.engine.workspace import workspace_usage, workspace_within_limits
from rcc.model import Commit
from rcc.tests.test_prefetch import make_cfg


def make_commit() -> Commit:
    return Commit(
        1,
        "aluno@example.com",
        1,
        1,
        Commit.STATUS_RUNNING,
        "",
        0,
        0.0,
        True,
        "",
        datetime.datetime.now(tz=datetime.UTC),
        None,
        None,
        None,
        "",
        None,
        "commits/1/main.py",
        1,
        1,
        1,
        "main.py",
    )


class WorkspaceUsageTests(unittest.TestCase):
    def test_counts_only_regular_files(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.txt").write_text("12345")
            Path(folder, "sub").mkdir()
            Path(folder, "sub", "b.txt").write_text("123")
            os.symlink("/etc/passwd", Path(folder, "link"))
            os.mkfifo(Path(folder, "fifo"))
            files, total = workspace_usage(folder)
            self.assertEqual(files, 2)
            self.assertEqual(total, 8)
            self.assertEqual(workspace_within_limits(folder, 8, 2), (True, 2, 8))
            self.assertEqual(workspace_within_limits(folder, 7, 2), (False, 2, 8))
            self.assertEqual(workspace_within_limits(folder, 8, 1), (False, 2, 8))

    def test_pipeline_publishes_an_error_and_cleans_an_over_quota_workspace(self):
        import asyncio

        class Provider:
            published = None

            async def publish_results(self, commit, results):
                self.published = (commit, results)

        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder, "commit_1")
            work.mkdir()
            Path(work, "big.bin").write_bytes(b"x" * 100)
            cfg = make_cfg(folder, max_workspace_bytes=10, max_workspace_files=10)
            commit = make_commit()
            provider = Provider()
            result = asyncio.run(
                _store_results(provider, None, commit, [], [], cfg, str(work))
            )
            self.assertTrue(result)
            self.assertEqual(commit.status, Commit.STATUS_ERROR)
            self.assertIn("excedeu o limite", commit.compiled_error)
            self.assertIsNotNone(provider.published)
            self.assertFalse(work.exists())


if __name__ == "__main__":
    unittest.main()
