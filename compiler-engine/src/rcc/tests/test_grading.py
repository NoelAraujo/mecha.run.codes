"""Unit tests for grading.process_test_results, in particular its handling
of a missing/malformed `monitor_out` file (compiler-monitor-oportunidades.md,
item B6): a sandbox-level failure should fail only the affected test case,
not raise and abort the whole batch.
"""

import datetime
import os
import tempfile
import unittest
from pathlib import Path
from typing import override
from unittest.mock import MagicMock

from rcc.engine.grading import diff, process_test_results
from rcc.model import Commit, TestCase, TestCaseResult


class TextGradingTests(unittest.TestCase):
    def test_tolerates_formatting_without_changing_words_or_numbers(self):
        cases = (
            ("Olá mundo.", "  Olá\n\t mundo  ", TestCaseResult.STATUS_CORRECT),
            ("Olá mundo", "Olá mundo.", TestCaseResult.STATUS_CORRECT),
            ("valor 1.5", "valor 15", TestCaseResult.STATUS_INCORRECT),
            ("a b", "ab", TestCaseResult.STATUS_INCORRECT),
            ("olá...", "olá", TestCaseResult.STATUS_INCORRECT),
            ("Olá", "olá", TestCaseResult.STATUS_MALFORMED),
            ("1", "1.", TestCaseResult.STATUS_INCORRECT),
        )
        with tempfile.TemporaryDirectory() as directory:
            expected = Path(directory) / "expected"
            actual = Path(directory) / "actual"
            for want, got, status in cases:
                with self.subTest(want=want, got=got):
                    expected.write_text(want, encoding="utf-8")
                    actual.write_text(got, encoding="utf-8")
                    self.assertEqual(
                        diff(str(actual), str(expected), TestCase.IO_TYPE_TEXT, None),
                        status,
                    )


def build_test_case(test_case_id: int = 1) -> TestCase:
    return TestCase(
        test_case_id,
        1,
        TestCase.IO_TYPE_TEXT,
        TestCase.IO_TYPE_TEXT,
        False,
        False,
        0,
        5,
        0,
        False,
        0,
        None,
        None,
    )


def build_commit() -> Commit:
    return Commit(
        1,
        "user@example.com",
        1,
        1,
        Commit.STATUS_RUNNING,
        "",
        0,
        0,
        False,
        "",
        datetime.datetime.now(tz=datetime.UTC),
        None,
        None,
        None,
        "",
        None,
        "hello.c",
        1,
        1,
        1,
        "hello.c",
        None,
    )


class TestProcessTestResultsRunInfoHandling(unittest.TestCase):
    tmpdir: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
    base_dir: str = ""
    storage: MagicMock = MagicMock()
    commit: Commit = build_commit()
    test_case: TestCase = build_test_case(1)

    @override
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.base_dir = self.tmpdir.name
        self.storage = MagicMock()
        self.commit = build_commit()
        self.test_case = build_test_case(1)
        # process_test_results always stats the `.error` file.
        with open(os.path.join(self.base_dir, "1.error"), "w") as f:
            _ = f.write("")

    @override
    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_missing_monitor_out_does_not_raise(self) -> None:
        # No `1.monitor_out` written at all (monitor never ran / container
        # setup failed before it could).
        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )
        self.assertIsInstance(result, TestCaseResult)
        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)
        self.storage.fetch_test_case_output_file.assert_not_called()

    def test_empty_monitor_out_does_not_raise(self) -> None:
        # `monitor_out` exists but is empty (e.g. the monitor binary itself
        # segfaulted before printing anything, per B4 in the audit doc).
        with open(os.path.join(self.base_dir, "1.monitor_out"), "w") as f:
            _ = f.write("")
        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )
        self.assertIsInstance(result, TestCaseResult)
        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)
        self.storage.fetch_test_case_output_file.assert_not_called()

    def test_malformed_monitor_out_does_not_raise(self) -> None:
        # Present but missing the `time=` key entirely.
        with open(os.path.join(self.base_dir, "1.monitor_out"), "w") as f:
            _ = f.write("exit_status=0\nsignal=\n")
        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )
        self.assertIsInstance(result, TestCaseResult)
        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)

    def test_well_formed_monitor_out_still_works(self) -> None:
        # Control case: a normal, well-formed monitor_out must still be
        # processed exactly as before (no change in behavior for the
        # common path).
        with open(os.path.join(self.base_dir, "1.monitor_out"), "w") as f:
            _ = f.write("exit_status=0\nsignal=\ntime=0.0123\n")
        with open(os.path.join(self.base_dir, "1.output"), "w") as f:
            _ = f.write("Hello, run.codes!\n")
        with open(os.path.join(self.base_dir, "1.out"), "w") as f:
            _ = f.write("Hello, run.codes!\n")

        def fake_fetch(_test_case: TestCase, destination: str) -> None:
            with open(destination, "w") as out:
                _ = out.write("Hello, run.codes!\n")

        self.storage.fetch_test_case_output_file.side_effect = fake_fetch

        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )
        self.assertEqual(result.status, TestCaseResult.STATUS_CORRECT)
        self.assertEqual(result.cpu_time, "0.0123")
        self.assertEqual(result.error, "")

    def test_ctest_case_uses_monitor_exit_status_and_keeps_one_summary(self) -> None:
        self.test_case.files = ["ctest-suite.zip"]
        case_dir = Path(self.base_dir) / f"test_{self.test_case.id}"
        case_dir.mkdir()
        (case_dir / "ctest-report.xml").write_bytes(
            b'<testsuites tests="3"><testsuite tests="3">'
            b'<testcase name="one"/><testcase name="two"/>'
            b'<testcase name="three"/></testsuite></testsuites>'
        )
        Path(self.base_dir, "1.monitor_out").write_text(
            "exit_status=0\nsignal=\ntime=0.1234\n", encoding="utf-8"
        )

        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )

        self.assertEqual(result.status, TestCaseResult.STATUS_CORRECT)
        self.assertEqual(result.cpu_time, "0.1234")
        self.assertEqual(
            result.status_message,
            '{"kind":"ctest","passed":3,"failed":0,"skipped":0,"failure_names":[],"result":"passed"}',
        )

    def test_ctest_assertion_failure_fails_even_if_report_is_forged_as_passing(
        self,
    ) -> None:
        self.test_case.files = ["ctest-suite.zip"]
        case_dir = Path(self.base_dir) / f"test_{self.test_case.id}"
        case_dir.mkdir()
        (case_dir / "ctest-report.xml").write_bytes(
            b'<testsuite tests="1"><testcase name="claimed-pass"/></testsuite>'
        )
        Path(self.base_dir, "1.monitor_out").write_text(
            "exit_status=1\nsignal=\ntime=0.2\n", encoding="utf-8"
        )

        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )

        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)

    def test_ctest_without_report_fails_closed_with_distinct_diagnostic(self) -> None:
        self.test_case.files = ["ctest-suite.zip"]
        Path(self.base_dir, "1.monitor_out").write_text(
            "exit_status=0\nsignal=\ntime=0.2\n", encoding="utf-8"
        )

        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )

        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)
        self.assertEqual(
            result.status_message,
            '{"kind":"ctest","report":"missing","result":"failed"}',
        )

    def test_incomplete_ctest_report_has_a_distinct_diagnostic(self) -> None:
        self.test_case.files = ["ctest-suite.zip"]
        case_dir = Path(self.base_dir) / f"test_{self.test_case.id}"
        case_dir.mkdir()
        (case_dir / "ctest-report.xml").write_bytes(
            b'<testsuite tests="2"><testcase name="one"/></testsuite>'
        )
        Path(self.base_dir, "1.monitor_out").write_text(
            "exit_status=0\nsignal=\ntime=0.2\n", encoding="utf-8"
        )

        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )

        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)
        self.assertEqual(
            result.status_message,
            '{"kind":"ctest","report":"incomplete","result":"failed"}',
        )

    def test_ctest_suite_with_no_executed_tests_fails_closed(self) -> None:
        self.test_case.files = ["ctest-suite.zip"]
        case_dir = Path(self.base_dir) / f"test_{self.test_case.id}"
        case_dir.mkdir()
        (case_dir / "ctest-report.xml").write_bytes(b'<testsuite tests="0"/>')
        Path(self.base_dir, "1.monitor_out").write_text(
            "exit_status=0\nsignal=\ntime=0.2\n", encoding="utf-8"
        )

        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )

        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)

    def test_text_output_file_is_compared_in_the_case_directory(self) -> None:
        self.test_case.output_type = TestCase.IO_TYPE_FILE_TEXT
        self.test_case.output_filename = "resultado.txt"
        case_dir = Path(self.base_dir) / f"test_{self.test_case.id}"
        case_dir.mkdir()
        (case_dir / "resultado.txt").write_text("42\n", encoding="utf-8")
        Path(self.base_dir, "1.monitor_out").write_text(
            "exit_status=0\nsignal=\ntime=0.1\n", encoding="utf-8"
        )
        Path(self.base_dir, "1.output").write_text("debug\n", encoding="utf-8")
        self.storage.fetch_test_case_output_file.side_effect = lambda _case, target: (
            Path(target).write_text("42\n", encoding="utf-8")
        )

        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )

        self.assertEqual(result.status, TestCaseResult.STATUS_CORRECT)

    def test_output_file_symlink_is_not_followed(self) -> None:
        self.test_case.output_type = TestCase.IO_TYPE_FILE_TEXT
        self.test_case.output_filename = "resultado.txt"
        case_dir = Path(self.base_dir) / f"test_{self.test_case.id}"
        case_dir.mkdir()
        target = Path(self.base_dir) / "outside.txt"
        target.write_text("42\n", encoding="utf-8")
        (case_dir / "resultado.txt").symlink_to(target)
        Path(self.base_dir, "1.monitor_out").write_text(
            "exit_status=0\nsignal=\ntime=0.1\n", encoding="utf-8"
        )
        Path(self.base_dir, "1.output").write_text("", encoding="utf-8")
        self.storage.fetch_test_case_output_file.side_effect = (
            lambda _case, destination: Path(destination).write_text(
                "42\n", encoding="utf-8"
            )
        )

        result = process_test_results(
            self.storage, self.commit, self.test_case, self.base_dir
        )

        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)


if __name__ == "__main__":
    _ = unittest.main()


class TestPlantedLinksAreNotFollowed(unittest.TestCase):
    """The workspace is writable by the submitted program: a link it plants must
    never make the engine read (or trust) a file outside the workspace."""

    tmpdir: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
    base_dir: str = ""
    outside: str = ""
    storage: MagicMock = MagicMock()

    @override
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.base_dir = os.path.join(self.tmpdir.name, "work")
        self.outside = os.path.join(self.tmpdir.name, "host")
        os.makedirs(self.base_dir)
        os.makedirs(self.outside)
        self.storage = MagicMock()

        def fetch(_test_case: TestCase, destination: str) -> None:
            with open(destination, "w") as out:
                _ = out.write("resposta secreta\n")

        self.storage.fetch_test_case_output_file.side_effect = fetch
        with open(os.path.join(self.base_dir, "1.monitor_out"), "w") as f:
            _ = f.write("exit_status=0\nsignal=\ntime=0.01\n")
        with open(os.path.join(self.base_dir, "1.error"), "w") as f:
            _ = f.write("")

    @override
    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def host_file(self, name: str, text: str) -> str:
        path = os.path.join(self.outside, name)
        with open(path, "w") as handle:
            _ = handle.write(text)
        return path

    def grade(self) -> TestCaseResult:
        return process_test_results(
            self.storage, build_commit(), build_test_case(1), self.base_dir
        )

    def test_output_linked_to_the_expected_answer_is_not_correct(self) -> None:
        answer = self.host_file("answer", "resposta secreta\n")
        os.symlink(answer, os.path.join(self.base_dir, "1.output"))
        self.assertEqual(self.grade().status, TestCaseResult.STATUS_INCORRECT)

    def test_regular_output_with_the_right_text_is_still_correct(self) -> None:
        with open(os.path.join(self.base_dir, "1.output"), "w") as f:
            _ = f.write("resposta secreta\n")
        self.assertEqual(self.grade().status, TestCaseResult.STATUS_CORRECT)

    def test_error_file_linked_to_an_empty_host_file_is_not_trusted(self) -> None:
        os.remove(os.path.join(self.base_dir, "1.error"))
        os.symlink("/dev/null", os.path.join(self.base_dir, "1.error"))
        with open(os.path.join(self.base_dir, "1.output"), "w") as f:
            _ = f.write("resposta secreta\n")
        self.assertEqual(self.grade().status, TestCaseResult.STATUS_INCORRECT)

    def test_monitor_report_linked_to_a_host_file_is_not_read(self) -> None:
        os.remove(os.path.join(self.base_dir, "1.monitor_out"))
        forged = self.host_file("forged", "exit_status=0\nsignal=\ntime=0.00\n")
        os.symlink(forged, os.path.join(self.base_dir, "1.monitor_out"))
        with open(os.path.join(self.base_dir, "1.output"), "w") as f:
            _ = f.write("resposta secreta\n")
        result = self.grade()
        self.assertEqual(result.status, TestCaseResult.STATUS_INCORRECT)
        self.assertEqual(result.cpu_time, -1)
