import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase, skipUnless

from rcc.engine.ctest_report import parse_ctest_report


class CTestReportTests(TestCase):
    @skipUnless(
        shutil.which("cmake") and shutil.which("ctest"), "CMake/CTest unavailable"
    )
    def test_report_generated_by_ctest_is_parsed_as_one_case(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            build = root / "build"
            (root / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.16)\n"
                "project(runcodes_ctest_fixture NONE)\n"
                "enable_testing()\n"
                "add_test(NAME passing COMMAND ${CMAKE_COMMAND} -E true)\n"
                "add_test(NAME failing COMMAND ${CMAKE_COMMAND} -E false)\n",
                encoding="utf-8",
            )
            subprocess.run(
                ["cmake", "-S", str(root), "-B", str(build)],
                check=True,
                capture_output=True,
                text=True,
            )
            report_path = root / "ctest-report.xml"
            result = subprocess.run(
                [
                    "ctest",
                    "--no-tests=error",
                    "--test-dir",
                    str(build),
                    "--output-junit",
                    str(report_path),
                    "--output-on-failure",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            report = parse_ctest_report(report_path.read_bytes())
            self.assertEqual((report.passed, report.failed, report.skipped), (1, 1, 0))
            self.assertEqual(report.failure_names, ("failing",))

    def test_many_tests_produce_one_summary(self):
        cases = '<testcase name="ok" status="run"/>' * 300
        result = parse_ctest_report(f"<testsuite>{cases}</testsuite>".encode())
        self.assertEqual(result.passed, 300)
        self.assertTrue(result.success)

    def test_ctest_junit_output_counts_plain_testcases_as_passed(self):
        report = b"""<?xml version="1.0" encoding="UTF-8"?>
        <testsuites tests="2" failures="1" errors="0" disabled="0" skipped="0" time="0.1">
          <testsuite name="unit" tests="2" failures="1" errors="0" disabled="0" skipped="0" time="0.1">
            <testcase name="works" classname="calc" time="0.01"/>
            <testcase name="fails" classname="calc" time="0.09"><failure message="assertion">expected 2</failure></testcase>
          </testsuite>
        </testsuites>"""
        result = parse_ctest_report(report)
        self.assertEqual((result.passed, result.failed, result.skipped), (1, 1, 0))
        self.assertEqual(result.failure_names, ("fails",))

    def test_incomplete_junit_report_is_rejected(self):
        report = b'<testsuite tests="2"><testcase name="only-one"/></testsuite>'
        with self.assertRaises(ValueError):
            parse_ctest_report(report)

    def test_doctype_detection_is_case_insensitive(self):
        with self.assertRaises(ValueError):
            parse_ctest_report(b"<!doctype testsuite><testsuite/>")

    def test_failure_and_skipped_are_distinct(self):
        report = b"""<testsuite>
          <testcase name="fails" status="fail"><failure/></testcase>
          <testcase name="disabled" status="notrun"><skipped/></testcase>
        </testsuite>"""
        result = parse_ctest_report(report)
        self.assertEqual((result.passed, result.failed, result.skipped), (0, 1, 1))
        self.assertFalse(result.success)

    def test_invalid_reports_are_rejected(self):
        for report in (b"<broken", b"<other/>", b"<!DOCTYPE testsuite><testsuite/>"):
            with self.subTest(report=report), self.assertRaises(ValueError):
                parse_ctest_report(report)

    def test_empty_report_does_not_pass(self):
        self.assertFalse(parse_ctest_report(b"<testsuite/>").success)
