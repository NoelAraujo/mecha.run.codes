"""Summarize CTest diagnostics. Do not use this report as authority for grades."""

from dataclasses import dataclass
from xml.etree import ElementTree

MAX_REPORT_BYTES = 1_000_000
MAX_FAILURE_NAMES = 20
MAX_TEST_CASES = 100_000
CTEST_SUITE_FILENAME = "ctest-suite.zip"
# Present when the case grades one GoogleTest suite of a shared package.
CTEST_GROUP_FILENAME = "ctest-group.json"


class IncompleteCTestReport(ValueError):
    """The report declared more or fewer test cases than it contains."""


@dataclass(frozen=True)
class CTestReport:
    passed: int
    failed: int
    skipped: int
    failure_names: tuple[str, ...]

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.skipped

    @property
    def success(self) -> bool:
        return self.passed > 0 and self.failed == 0


def parse_ctest_report(report: bytes) -> CTestReport:
    if len(report) > MAX_REPORT_BYTES:
        raise ValueError("CTest report exceeds the size limit.")
    try:
        xml = report.decode("utf-8-sig")
        if "<!doctype" in xml.lower() or "\x00" in xml:
            raise ValueError("Unsupported declaration in CTest report.")
        root = ElementTree.fromstring(xml)
    except (UnicodeError, ElementTree.ParseError) as error:
        raise ValueError("Invalid CTest report.") from error
    if root.tag not in {"testsuites", "testsuite"}:
        raise ValueError("Expected a JUnit test suite.")

    cases = list(root.iter("testcase"))
    if len(cases) > MAX_TEST_CASES:
        raise ValueError("CTest report contains too many test cases.")
    # CTest's JUnit output declares aggregate counts. Reject truncated or
    # inconsistent reports instead of treating the tests that happened to be
    # present as the complete suite.
    for suite in (
        element for element in root.iter() if element.tag in {"testsuite", "testsuites"}
    ):
        declared_tests = suite.get("tests")
        if declared_tests is not None:
            try:
                expected = int(declared_tests)
            except ValueError as error:
                raise ValueError("Invalid test count in CTest report.") from error
            actual = sum(1 for case in suite.iter("testcase"))
            if expected < 0 or expected != actual:
                raise IncompleteCTestReport("Incomplete CTest report.")

    passed = failed = skipped = 0
    failure_names: list[str] = []
    for case in cases:
        status = case.get("status")
        if status == "fail" or any(
            case.find(tag) is not None for tag in ("failure", "error")
        ):
            failed += 1
            if len(failure_names) < MAX_FAILURE_NAMES:
                failure_names.append(case.get("name", "")[:200])
        elif status == "notrun" or case.find("skipped") is not None:
            skipped += 1
        elif status in (None, "run"):
            passed += 1
        else:
            raise ValueError("Unknown test status in CTest report.")
    return CTestReport(passed, failed, skipped, tuple(failure_names))
