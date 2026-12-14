from types import SimpleNamespace
from unittest.mock import patch

from django.http import Http404
from django.test import SimpleTestCase

from apps.core import academic
from apps.core.academic import SubmissionCasesView
from apps.core.access import OfferingAccess


class FakeQuerySet(list):
    def filter(self, **_kwargs):
        return self

    def select_related(self, *_args):
        return self

    def order_by(self, *_args):
        return self


def case_result(
    case_id: int,
    *,
    show_input=False,
    show_expected_output=False,
    show_user_output=False,
    expected="14\n",
    obtained="14\n",
    output_type=1,
    status=1,
):
    exercise_case = SimpleNamespace(
        pk=case_id,
        input="7\n",
        input_type=1,
        output=expected,
        output_type=output_type,
        show_input=show_input,
        show_expected_output=show_expected_output,
        show_user_output=show_user_output,
    )
    return SimpleNamespace(
        exercise_case_id=case_id,
        exercise_case=exercise_case,
        status=status,
        cputime="0.1",
        memused=1024,
        output=obtained,
        output_type=1,
        status_message="",
        error="",
    )


class SubmissionCaseVisibilityTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(self.settings(RUNCODES_STORAGE_ROOT="/nonexistent-storage"))

    def response(self, access, results, *, submission_email):
        view = SubmissionCasesView()
        submission = SimpleNamespace(
            pk=1,
            exercise=SimpleNamespace(offering_id=2),
            user_email_id=submission_email,
        )
        view.submission = lambda request, pk: (submission, access)
        objects = SimpleNamespace(filter=lambda **_kwargs: FakeQuerySet(results))
        with patch.object(
            academic, "LegacyCaseResult", SimpleNamespace(objects=objects)
        ):
            return view.get(SimpleNamespace(), 1)

    def test_teacher_sees_closed_cases_fully(self):
        access = OfferingAccess(email="teacher@example.invalid", role=2)
        results = [case_result(1, show_input=None, show_expected_output=None)]
        # Legacy NULLs must not hide the case from the teaching staff.
        results[0].exercise_case.show_user_output = None

        data = self.response(
            access, results, submission_email="student@example.invalid"
        ).data[0]

        self.assertEqual(data["input"], "7\n")
        self.assertEqual(data["expected_output"], "14\n")
        self.assertEqual(data["user_output"], "14\n")
        self.assertTrue(data["show_input"])
        self.assertTrue(data["show_expected_output"])
        self.assertTrue(data["show_user_output"])

    def test_monitor_and_administrator_also_see_every_case(self):
        for access in (
            OfferingAccess(email="monitor@example.invalid", role=1),
            OfferingAccess(email="admin@example.invalid", role=None, is_admin=True),
        ):
            with self.subTest(access=access):
                data = self.response(
                    access,
                    [case_result(1)],
                    submission_email="student@example.invalid",
                ).data[0]
                self.assertEqual(data["expected_output"], "14\n")
                self.assertEqual(data["user_output"], "14\n")
                self.assertTrue(data["show_expected_output"])
                self.assertTrue(data["show_user_output"])

    def test_student_receives_only_explicitly_revealed_cases(self):
        access = OfferingAccess(email="student@example.invalid", role=0)
        data = self.response(
            access,
            [case_result(1, show_input=True, show_expected_output=True)],
            submission_email="student@example.invalid",
        ).data[0]

        self.assertEqual(data["input"], "7\n")
        self.assertEqual(data["expected_output"], "14\n")
        self.assertTrue(data["show_input"])
        self.assertTrue(data["show_expected_output"])
        self.assertIsNone(data["user_output"])
        self.assertFalse(data["show_user_output"])

    def test_closed_case_is_null_and_disabled_for_students(self):
        access = OfferingAccess(email="student@example.invalid", role=0)
        data = self.response(
            access,
            [case_result(1)],
            submission_email="student@example.invalid",
        ).data[0]

        self.assertIsNone(data["input"])
        self.assertIsNone(data["expected_output"])
        self.assertIsNone(data["user_output"])
        self.assertFalse(data["show_input"])
        self.assertFalse(data["show_expected_output"])
        self.assertFalse(data["show_user_output"])

    def test_student_cannot_read_another_students_submission(self):
        access = OfferingAccess(email="student@example.invalid", role=0)
        with self.assertRaises(Http404):
            self.response(
                access,
                [case_result(1, show_expected_output=True)],
                submission_email="other@example.invalid",
            )

    def test_binary_user_output_is_not_dumped_as_text(self):
        access = OfferingAccess(email="teacher@example.invalid", role=2)
        result = case_result(1)
        result.output_type = 3
        data = self.response(
            access, [result], submission_email="student@example.invalid"
        ).data[0]

        self.assertIsNone(data["user_output"])
        self.assertTrue(data["show_user_output"])
        self.assertEqual(data["user_output_state"], "binary")

    def test_empty_user_output_is_available_and_missing_output_is_unavailable(self):
        access = OfferingAccess(email="teacher@example.invalid", role=2)
        empty = case_result(1, obtained="", status=2)
        missing = case_result(2, obtained=None, status=2)
        passed = case_result(3, obtained="", status=1)

        data = self.response(
            access, [empty, missing, passed], submission_email="student@example.invalid"
        ).data

        self.assertEqual(data[0]["user_output"], "")
        self.assertEqual(data[0]["user_output_state"], "available")
        self.assertIsNone(data[1]["user_output"])
        self.assertEqual(data[1]["user_output_state"], "unavailable")
        self.assertEqual(data[2]["user_output_state"], "not_stored")
