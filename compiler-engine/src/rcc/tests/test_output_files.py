"""The output directory is written by untrusted code: never follow what it plants."""

import os
import tempfile
import threading
import unittest
import zipfile

from rcc.engine.workspace import prepare_output_file
from rcc.tests.test_prefetch import make_cfg, make_commit


class OutputFilesTests(unittest.TestCase):
    base: str = ""
    outside: str = ""
    out: str = ""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = os.path.join(folder.name, "work")
        self.outside = os.path.join(folder.name, "host")
        self.out = os.path.join(self.base, "outputfiles")
        os.makedirs(self.out)
        os.makedirs(self.outside)

    def host_file(self, name: str, content: bytes) -> str:
        path = os.path.join(self.outside, name)
        with open(path, "wb") as handle:
            handle.write(content)
        return path

    def package(self) -> dict[str, bytes]:
        cfg = make_cfg(self.base)
        archive = prepare_output_file(cfg, make_commit(), self.base)
        with zipfile.ZipFile(archive) as bundle:
            return {name: bundle.read(name) for name in bundle.namelist()}

    def test_regular_files_are_packaged_and_long_logs_are_cut(self):
        with open(os.path.join(self.out, "1.output"), "w") as handle:
            handle.write("ok\n")
        with open(os.path.join(self.out, "2.error"), "wb") as handle:
            handle.write(b"x" * 2_000_000)
        os.makedirs(os.path.join(self.out, "sub"))
        with open(os.path.join(self.out, "sub", "a.txt"), "w") as handle:
            handle.write("nested")
        files = self.package()
        self.assertEqual(files["1.output"], b"ok\n")
        self.assertEqual(len(files["2.error"]), 1_048_576)
        self.assertEqual(files["sub/a.txt"], b"nested")

    def test_symlink_to_a_host_file_is_not_leaked_or_modified(self):
        secret = self.host_file("secret.txt", b"SEGREDO")
        big = self.host_file("big.dat", b"A" * 3_000_000)
        os.symlink(secret, os.path.join(self.out, "leak.txt"))
        os.symlink(big, os.path.join(self.out, "2.error"))
        files = self.package()
        self.assertNotIn("leak.txt", files)
        self.assertNotIn("2.error", files)
        self.assertEqual(os.path.getsize(big), 3_000_000)

    def test_symlink_to_an_unwritable_target_does_not_break_packaging(self):
        os.symlink("/etc/hostname", os.path.join(self.out, "1.error"))
        with open(os.path.join(self.out, "1.output"), "w") as handle:
            handle.write("ok")
        self.assertEqual(self.package(), {"1.output": b"ok"})

    def test_symlinked_directory_is_not_followed(self):
        self.host_file("inside.txt", b"HOST")
        os.symlink(self.outside, os.path.join(self.out, "dir"))
        self.assertEqual(self.package(), {})

    def test_output_directory_replaced_by_a_symlink_is_ignored(self):
        self.host_file("inside.txt", b"HOST")
        os.rmdir(self.out)
        os.symlink(self.outside, self.out)
        self.assertEqual(self.package(), {})

    def test_fifo_does_not_hang_packaging(self):
        os.mkfifo(os.path.join(self.out, "1.output"))
        with open(os.path.join(self.out, "2.output"), "w") as handle:
            handle.write("ok")
        result: dict[str, bytes] = {}
        worker = threading.Thread(target=lambda: result.update(self.package()))
        worker.daemon = True
        worker.start()
        worker.join(5)
        self.assertFalse(worker.is_alive(), "packaging blocked on a FIFO")
        self.assertEqual(result, {"2.output": b"ok"})

    def test_failed_text_case_stores_plain_output_and_ignores_symlink(self):
        from rcc.engine.grading import process_test_results
        from rcc.model import TestCase, TestCaseResult

        class FakeStorage:
            def __init__(self, expected: str) -> None:
                self.expected = expected

            def fetch_test_case_output_file(
                self, _test_case: TestCase, dest: str
            ) -> None:
                with open(dest, "w", encoding="utf-8") as handle:
                    handle.write(self.expected)

        def write_run(case_id: int, out_content: str | None, *, symlink: str | None = None) -> None:
            with open(os.path.join(self.base, f"{case_id}.monitor_out"), "w") as handle:
                handle.write("exit_status=0\nsignal=\ntime=0.01\n")
            with open(os.path.join(self.base, f"{case_id}.error"), "w") as handle:
                handle.write("")
            target = os.path.join(self.base, f"{case_id}.output")
            if symlink is not None:
                os.symlink(symlink, target)
            elif out_content is not None:
                with open(target, "w", encoding="utf-8") as handle:
                    handle.write(out_content)

        def make_case(case_id: int) -> TestCase:
            return TestCase(
                case_id, 1, 1, 1, True, True, 128, 5, 16, True, 1024, None, None
            )

        commit = make_commit()
        failed_case = make_case(10)
        write_run(10, "Ola,Ana!\n")
        res_fail = process_test_results(FakeStorage("Ola, Ana!\n"), commit, failed_case, self.base)
        self.assertEqual(res_fail.status, TestCaseResult.STATUS_INCORRECT)
        self.assertEqual(res_fail.output, "Ola,Ana!\n")
        self.assertEqual(res_fail.output_type, TestCase.IO_TYPE_TEXT)

        passed_case = make_case(11)
        write_run(11, "Ola, Ana!\n")
        res_pass = process_test_results(FakeStorage("Ola, Ana!\n"), commit, passed_case, self.base)
        self.assertEqual(res_pass.status, TestCaseResult.STATUS_CORRECT)
        self.assertEqual(res_pass.output, "")

        secret = self.host_file("host_secret.txt", b"NAO_VAZAR")
        symlink_case = make_case(12)
        write_run(12, None, symlink=secret)
        res_sym = process_test_results(FakeStorage("ok\n"), commit, symlink_case, self.base)
        self.assertEqual(res_sym.status, TestCaseResult.STATUS_INCORRECT)
        self.assertEqual(res_sym.output, "")


if __name__ == "__main__":
    unittest.main()
