from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.core.submission_bundle import BundleSubmissionData


class BundleSubmissionSerializerTests(SimpleTestCase):
    def test_includes_student_cases_comments_and_diagnostic(self):
        submission = SimpleNamespace(
            pk=1,
            exercise_id=7,
            user_email_id="aluno@example.invalid",
            status=5,
            score=Decimal("10.00"),
            corrects=3,
            commit_time=datetime(2026, 11, 26, tzinfo=UTC),
            compiled=True,
            compiled_error="",
        )
        case = SimpleNamespace(
            pk=10,
            input="1 2",
            input_type=1,
            output="3",
            output_type=1,
            show_input=True,
            show_expected_output=True,
            show_user_output=True,
        )
        result = SimpleNamespace(
            pk=100,
            commit_id=1,
            exercise_case_id=10,
            exercise_case=case,
            status=1,
            cputime=Decimal("0.01"),
            memused=1024,
            output="",
            output_type=1,
            status_message="",
            error="",
        )
        comment = SimpleNamespace(
            id=1,
            submission_id=1,
            author_email="professor@example.invalid",
            text="Bom trabalho.",
            created_at=datetime(2026, 11, 26, tzinfo=UTC),
        )

        data = BundleSubmissionData(
            submission,
            context={
                "cases_by_commit": {1: [result]},
                "comments_by_commit": {1: [comment]},
                "case_context": {"staff": True, "cases": {10: case}},
            },
        ).data

        self.assertEqual(data["user_email_id"], "aluno@example.invalid")
        self.assertEqual(data["cases"][0]["exercise_case_id"], 10)
        self.assertEqual(data["cases"][0]["user_output_state"], "not_stored")
        self.assertEqual(data["comments"][0]["text"], "Bom trabalho.")

    def test_submission_item_bundle_requires_login(self):
        response = self.client.get("/api/v1/submissions/1/bundle")
        self.assertEqual(response.status_code, 403)
