from django.test import SimpleTestCase

from apps.core.academic import CaseData, SubmissionDetailData
from apps.core.models import GradingExecution, LegacyCaseResult, LegacySubmission


class SubmissionFeedbackTests(SimpleTestCase):
    def test_compilation_diagnosis_does_not_include_raw_compiler_output(self):
        submission = LegacySubmission(
            pk=1,
            exercise_id=2,
            status=4,
            compiled=False,
            compiled_error="private workspace path and case contents",
        )

        class EmptyExecutionQuery:
            def filter(self, **_kwargs):
                return self

            def order_by(self, _field):
                return self

            def first(self):
                return None

        original = GradingExecution.objects
        GradingExecution.objects = type(
            "Manager", (), {"filter": lambda *_args, **_kwargs: EmptyExecutionQuery()}
        )()
        try:
            data = SubmissionDetailData(submission).data
            no_diagnosis = SubmissionDetailData(LegacySubmission(status=5)).data
        finally:
            GradingExecution.objects = original

        self.assertEqual(data["diagnostic"], "compilation_failed")
        self.assertNotIn("compiled_error", data)
        self.assertIsNone(no_diagnosis["diagnostic"])

    def test_case_diagnoses_expose_only_stable_codes(self):
        for status, monitor, expected in (
            (0, "SIGXCPU", "time_limit"),
            (0, "SIGXFSZ", "output_limit"),
            (0, "SIGSEGV", "runtime_error"),
            (0, "-1", "checker_error"),
            (0, "private data", "incorrect"),
            (1, "", "correct"),
            (2, "", "malformed"),
        ):
            with self.subTest(status=status, monitor=monitor):
                result = LegacyCaseResult(
                    exercise_case_id=3,
                    status=status,
                    status_message=monitor,
                    output="private input",
                    error="internal path",
                )
                data = CaseData(result).data
                self.assertEqual(data["diagnostic"], expected)
                self.assertNotIn("output", data)
                self.assertNotIn("error", data)

    def test_ctest_summary_is_structured_and_staff_only(self):
        import json

        result = LegacyCaseResult(
            exercise_case_id=3,
            status=0,
            status_message=json.dumps(
                {
                    "kind": "ctest",
                    "passed": 4,
                    "failed": 1,
                    "skipped": 2,
                    "failure_names": ["assertion-name"],
                    "result": "assertion_failure",
                }
            ),
            output="private test output",
        )
        teacher_data = CaseData(result, context={"staff": True}).data
        student_data = CaseData(result, context={"staff": False}).data

        self.assertEqual(
            teacher_data["ctest_summary"],
            {
                "kind": "ctest",
                "passed": 4,
                "failed": 1,
                "skipped": 2,
                "failure_names": ["assertion-name"],
                "result": "assertion_failure",
            },
        )
        self.assertIsNone(student_data["ctest_summary"])
        self.assertNotIn("private test output", str(student_data))

    def test_ctest_summary_preserves_report_failure_states_without_raw_json(self):
        import json

        for report_state in ("missing", "invalid", "incomplete"):
            with self.subTest(report_state=report_state):
                result = LegacyCaseResult(
                    exercise_case_id=3,
                    status=0,
                    status_message=json.dumps(
                        {"kind": "ctest", "report": report_state}
                    ),
                )
                data = CaseData(result, context={"staff": True}).data
                self.assertEqual(
                    data["ctest_summary"],
                    {"kind": "ctest", "report": report_state},
                )
                self.assertNotIn("status_message", data)
