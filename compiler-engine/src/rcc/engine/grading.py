"""Grading: compare outputs, collect results, compute scores."""

import configparser
import filecmp
import itertools as it
import json
import logging
import os
import re
import stat
import tempfile
from typing import TYPE_CHECKING, TextIO

from ..cmp import number_cmp, relaxed_text_cmp, text_cmp, text_cmp2
from ..config import DEFAULT_LOGGER
from ..model import Commit, TestCase, TestCaseResult
from ..util import count_if
from .ctest_report import (
    CTEST_SUITE_FILENAME,
    CTestReport,
    IncompleteCTestReport,
    parse_ctest_report,
)

MAX_CASE_FILE_BYTES = 1_000_000
MAX_STORED_OUTPUT_BYTES = 64 * 1024


def read_stored_output(path: str) -> str:
    """Safely read bounded UTF-8 text output from a plain file for diffing."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError:
        return ""
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return ""
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            raw = stream.read(MAX_STORED_OUTPUT_BYTES + 1)
    except OSError:
        return ""
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    truncated = len(raw) > MAX_STORED_OUTPUT_BYTES
    text = raw[:MAX_STORED_OUTPUT_BYTES].decode("utf-8", errors="replace")
    text = text.replace("\x00", "")
    return f"{text}\n[conteúdo truncado]" if truncated else text

if TYPE_CHECKING:
    from ..provider.storage import StorageProvider


def diff(
    user_fname: str, test_fname: str, output_type: int, abs_error: float | None
) -> int:
    if output_type == TestCase.IO_TYPE_TEXT:
        if text_cmp(user_fname, test_fname) or relaxed_text_cmp(user_fname, test_fname):
            return TestCaseResult.STATUS_CORRECT
        elif text_cmp2(user_fname, test_fname):
            return TestCaseResult.STATUS_MALFORMED
        return TestCaseResult.STATUS_INCORRECT
    elif output_type == TestCase.IO_TYPE_NUMERIC:
        if number_cmp(user_fname, test_fname, abs_error or 0.0):
            return TestCaseResult.STATUS_CORRECT
        return TestCaseResult.STATUS_INCORRECT
    elif output_type == TestCase.IO_TYPE_BINARY:
        if filecmp.cmp(user_fname, test_fname, shallow=False):
            return TestCaseResult.STATUS_CORRECT
        return TestCaseResult.STATUS_INCORRECT
    raise ValueError(f"Unknown test case output type: {output_type}")


def is_plain_file(path: str) -> bool:
    """A regular file, not a link: the workspace is writable by the submission."""
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def open_plain_file(path: str) -> TextIO:
    return open(path, opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW))


def copy_case_output_file(base_dir: str, test_case: TestCase) -> str | None:
    """Copy a regular text output from its case directory without following links."""
    filename = test_case.output_filename
    if not filename or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", filename):
        return None
    case_dir = os.path.join(base_dir, f"test_{test_case.id}")
    directory_fd = None
    source_fd = None
    destination = None
    try:
        directory_fd = os.open(case_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        source_fd = os.open(
            filename,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory_fd,
        )
        if not stat.S_ISREG(os.fstat(source_fd).st_mode):
            return None
        with os.fdopen(source_fd, "rb") as source:
            source_fd = None
            content = source.read(MAX_CASE_FILE_BYTES + 1)
        if len(content) > MAX_CASE_FILE_BYTES:
            return None
        temporary_fd, destination = tempfile.mkstemp(
            prefix="case-output-", dir=base_dir
        )
        with os.fdopen(temporary_fd, "wb") as output:
            output.write(content)
        return destination
    except OSError:
        if destination is not None:
            try:
                os.unlink(destination)
            except OSError:
                pass
        return None
    finally:
        if source_fd is not None:
            os.close(source_fd)
        if directory_fd is not None:
            os.close(directory_fd)


def process_test_results(
    storage_provider: StorageProvider,
    commit: Commit,
    test_case: TestCase,
    base_dir: str,
) -> TestCaseResult:
    logger = logging.getLogger(DEFAULT_LOGGER)
    user_out_fname = os.path.join(base_dir, f"{test_case.id}.output")
    user_err_fname = os.path.join(base_dir, f"{test_case.id}.error")
    run_info_fname = os.path.join(base_dir, f"{test_case.id}.monitor_out")
    run_info = configparser.ConfigParser(allow_no_value=True)
    try:
        with open_plain_file(run_info_fname) as run_info_file:
            run_info.read_file(it.chain(("[info]",), run_info_file))
        run_signal = run_info["info"]["signal"]
        run_time = run_info["info"]["time"]
    except (OSError, KeyError) as exc:
        # The monitor binary did not run, or crashed before writing a
        # well-formed `monitor_out` (missing file, or missing/malformed
        # keys). This is a sandbox/infra failure, not a judgement on the
        # submission: fail only this test case instead of letting the
        # exception abort every other test case in the batch.
        logger.error(
            f"[{commit.id}] ({test_case.id}) Unreadable monitor output '{run_info_fname}': {exc}"
        )
        return TestCaseResult(
            commit.id,
            test_case.id,
            -1,
            TestCaseResult.STATUS_INCORRECT,
            "-1",
        )
    if CTEST_SUITE_FILENAME in test_case.files:
        return process_ctest_result(
            commit, test_case, base_dir, run_info, run_time, run_signal
        )
    captured_output = ""
    if (
        not is_plain_file(user_err_fname)
        or not is_plain_file(user_out_fname)
        or len(run_signal) != 0
        or os.lstat(user_err_fname).st_size != 0
    ):
        test_status = TestCaseResult.STATUS_INCORRECT
        if test_case.output_type != TestCase.IO_TYPE_BINARY:
            captured_output = read_stored_output(user_out_fname)
    else:
        test_out_fname = os.path.join(base_dir, f"{test_case.id}.out")
        storage_provider.fetch_test_case_output_file(test_case, test_out_fname)
        if (
            test_case.output_type == TestCase.IO_TYPE_NUMERIC
            and test_case.abs_error is None
        ):
            logger.debug(f"[{commit.id}] ({test_case.id}) Error margin is not set")
            test_case.abs_error = 0.0
        if test_case.output_type == TestCase.IO_TYPE_FILE_TEXT:
            actual_file = copy_case_output_file(base_dir, test_case)
            if actual_file is None:
                test_status = TestCaseResult.STATUS_INCORRECT
            else:
                try:
                    test_status = diff(
                        actual_file, test_out_fname, TestCase.IO_TYPE_TEXT, None
                    )
                    if test_status != TestCaseResult.STATUS_CORRECT:
                        captured_output = read_stored_output(actual_file)
                finally:
                    os.unlink(actual_file)
        else:
            test_status = diff(
                user_out_fname,
                test_out_fname,
                test_case.output_type,
                test_case.abs_error,
            )
            if (
                test_status != TestCaseResult.STATUS_CORRECT
                and test_case.output_type != TestCase.IO_TYPE_BINARY
            ):
                captured_output = read_stored_output(user_out_fname)
    return TestCaseResult(
        commit.id,
        test_case.id,
        run_time,
        test_status,
        run_signal,
        output=captured_output,
        output_type=test_case.output_type,
    )


def process_ctest_result(
    commit: Commit,
    test_case: TestCase,
    base_dir: str,
    run_info: configparser.ConfigParser,
    run_time: str,
    run_signal: str,
) -> TestCaseResult:
    """Use monitor status for grading; treat JUnit XML as bounded diagnostics."""
    logger = logging.getLogger(DEFAULT_LOGGER)
    try:
        exit_status = run_info.getint("info", "exit_status")
    except ValueError, configparser.Error:
        exit_status = -1

    report_path = os.path.join(base_dir, f"test_{test_case.id}", "ctest-report.xml")
    report = None
    report_state = "missing"
    try:
        report_stat = os.lstat(report_path)
    except FileNotFoundError:
        report_stat = None
    except OSError:
        report_stat = None
        report_state = "invalid"
    if report_stat is not None:
        report_state = "invalid"
    if report_stat is not None and stat.S_ISREG(report_stat.st_mode):
        try:
            descriptor = os.open(report_path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as report_file:
                report = parse_ctest_report(report_file.read(1_000_001))
            report_state = "valid"
        except IncompleteCTestReport as error:
            report_state = "incomplete"
            logger.info("Incomplete CTest report for case %s: %s", test_case.id, error)
        except (OSError, ValueError) as error:
            logger.info("Invalid CTest report for case %s: %s", test_case.id, error)

    result_status = TestCaseResult.STATUS_INCORRECT
    if report is None:
        status_message = json.dumps(
            {
                "kind": "ctest",
                "report": report_state,
                "result": "failed",
            },
            separators=(",", ":"),
        )
    else:
        status_message = json.dumps(
            {
                "kind": "ctest",
                "passed": report.passed,
                "failed": report.failed,
                "skipped": report.skipped,
                "failure_names": report.failure_names,
                "result": _ctest_result_state(exit_status, run_signal, report),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if _ctest_result_state(exit_status, run_signal, report) == "passed":
            result_status = TestCaseResult.STATUS_CORRECT
    return TestCaseResult(
        commit.id, test_case.id, run_time, result_status, status_message
    )


def _ctest_result_state(exit_status: int, signal: str, report: CTestReport) -> str:
    if signal:
        return "runtime_signal"
    if report.total == 0:
        return "no_tests_executed"
    if exit_status != 0:
        return "assertion_failure" if report.failed else "execution_failed"
    if report.success:
        return "passed"
    return "assertion_failure" if report.failed else "no_tests_executed"


def process_test_results_batch(
    storage_provider: StorageProvider,
    commit: Commit,
    test_cases: list[TestCase],
    base_dir: str,
) -> list[TestCaseResult]:
    """Run :func:`process_test_results` for every test case (sync helper).

    Called through ``asyncio.to_thread``: the per-case S3 downloads inside
    :func:`process_test_results` are blocking calls.
    """
    return [
        process_test_results(storage_provider, commit, test_case, base_dir)
        for test_case in test_cases
    ]


def compute_score(
    commit: Commit, test_cases: list[TestCase], test_results: list[TestCaseResult]
) -> None:
    if commit.status == Commit.STATUS_ERROR:
        commit.corrects = 0
        commit.score = 0
        return

    def is_correct(test_result: TestCaseResult) -> bool:
        return test_result.status == TestCaseResult.STATUS_CORRECT

    commit.corrects = count_if(is_correct, test_results)
    # Score starts at 10 and is reduced proportionally to the weight of the
    # incorrect test cases (every case weighs 1 unless it grades a test group).
    weights = {case.id: case.weight for case in test_cases}
    commit.score = 10.0
    if len(test_cases) > 0:
        correct_weight = sum(
            weights[result.test_case_id]
            for result in test_results
            if is_correct(result)
        )
        total_weight = sum(weights.values())
        commit.score *= correct_weight / total_weight if total_weight else 0
    # A case worth nothing does not keep the submission incomplete.
    correct_ids = {r.test_case_id for r in test_results if is_correct(r)}
    if all(case.id in correct_ids for case in test_cases if case.weight):
        commit.status = Commit.STATUS_COMPLETED
    else:
        commit.status = Commit.STATUS_INCOMPLETE
