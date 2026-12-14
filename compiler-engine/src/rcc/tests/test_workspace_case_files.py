import asyncio
import tempfile
import unittest
from pathlib import Path

from rcc.engine.workspace import copy_test_case_files
from rcc.model import TestCase


class CaseFileWorkspaceTests(unittest.TestCase):
    def test_file_input_is_copied_into_the_test_working_directory(self):
        class Storage:
            def fetch_test_case_input_file(self, _case, destination):
                Path(destination).write_bytes(b"")

            def fetch_test_case_files(self, case, destination):
                self.destination = Path(destination)
                (self.destination / case.input_filename).write_text(
                    "42\n", encoding="utf-8"
                )

        case = TestCase(
            17,
            4,
            2,
            4,
            False,
            False,
            0,
            5,
            0,
            False,
            0,
            None,
            None,
            files=["entrada.txt"],
            input_filename="entrada.txt",
            output_filename="resultado.txt",
        )
        storage = Storage()
        with tempfile.TemporaryDirectory() as temporary:
            asyncio.run(
                copy_test_case_files(storage, [case], temporary, asyncio.Semaphore(1))
            )
            input_file = Path(temporary) / "test_17" / "entrada.txt"
            self.assertEqual(input_file.read_text(encoding="utf-8"), "42\n")
            self.assertEqual(storage.destination, input_file.parent)


if __name__ == "__main__":
    _ = unittest.main()
