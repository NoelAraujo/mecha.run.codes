import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import cast

from rcc.model import Commit
from rcc.provider.storage.local import LocalStorage


class LocalStorageTests(unittest.TestCase):
    def test_reads_submission_and_publishes_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "commits" / "exercise" / "submission.py"
            source.parent.mkdir(parents=True)
            source.write_text("print(42)")
            storage = LocalStorage(root)
            commit = cast(Commit, SimpleNamespace(aws_key="exercise/submission.py"))

            target = root / "run.py"
            storage.fetch_commit_file(commit, str(target))
            self.assertEqual(target.read_text(), "print(42)")

            storage.store_commit_output(commit, str(target))
            self.assertEqual((root / "outputfiles" / "run.py").read_text(), "print(42)")

    def test_rejects_keys_outside_storage(self):
        with tempfile.TemporaryDirectory() as folder:
            storage = LocalStorage(Path(folder))
            with self.assertRaises(ValueError):
                storage.fetch_exercise_file("../../../outside", str(Path(folder) / "target"))
