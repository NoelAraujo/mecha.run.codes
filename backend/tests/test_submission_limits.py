"""Limite de submissões por exercício e contagem de tentativas do aluno."""

import os
from datetime import UTC, date, datetime, timedelta
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.academic import ExerciseData
from apps.core.models import (
    ExerciseSubmissionLimit,
    LegacyAllowedFile,
    LegacyCourse,
    LegacyEnrollment,
    LegacyOffering,
    LegacySubmission,
    LegacyUniversity,
    LegacyUser,
)
from apps.core.student_preview import StudentViewData
from apps.core.submission_limits import (
    MAX_SUBMISSION_LIMIT,
    submission_limit_error,
    submission_quota,
)
from apps.core.teaching import ExerciseInput


class SubmissionLimitUnitTests(SimpleTestCase):
    def test_quota_for_unlimited_exercise_preserves_open_window(self):
        open_quota = submission_quota(None, used=4, is_open=True)
        self.assertIsNone(open_quota.max_submissions)
        self.assertEqual(open_quota.used, 4)
        self.assertIsNone(open_quota.remaining)
        self.assertFalse(open_quota.exhausted)
        self.assertTrue(open_quota.can_submit)

        closed_quota = submission_quota(None, used=0, is_open=False)
        self.assertFalse(closed_quota.can_submit)
        self.assertFalse(closed_quota.exhausted)

    def test_quota_for_limited_exercise_tracks_remaining_and_exhaustion(self):
        available = submission_quota(3, used=1, is_open=True)
        self.assertEqual(available.max_submissions, 3)
        self.assertEqual(available.used, 1)
        self.assertEqual(available.remaining, 2)
        self.assertFalse(available.exhausted)
        self.assertTrue(available.can_submit)

        at_limit = submission_quota(3, used=3, is_open=True)
        self.assertEqual(at_limit.remaining, 0)
        self.assertTrue(at_limit.exhausted)
        self.assertFalse(at_limit.can_submit)

        lowered_below_used = submission_quota(2, used=5, is_open=True)
        self.assertEqual(lowered_below_used.remaining, 0)
        self.assertTrue(lowered_below_used.exhausted)
        self.assertFalse(lowered_below_used.can_submit)

        closed_with_remaining = submission_quota(3, used=1, is_open=False)
        self.assertEqual(closed_with_remaining.remaining, 2)
        self.assertFalse(closed_with_remaining.exhausted)
        self.assertFalse(closed_with_remaining.can_submit)

    def test_limit_error_message_handles_singular_and_plural(self):
        self.assertIn("1 tentativa", submission_limit_error(1))
        self.assertIn("3 tentativas", submission_limit_error(3))

    def test_exercise_input_validates_max_submissions_bounds(self):
        field = ExerciseInput().fields["max_submissions"]
        self.assertIsNone(field.run_validation(None))
        self.assertEqual(field.run_validation(1), 1)
        self.assertEqual(
            field.run_validation(MAX_SUBMISSION_LIMIT), MAX_SUBMISSION_LIMIT
        )
        for invalid in (0, -2, MAX_SUBMISSION_LIMIT + 1, "abc"):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                field.run_validation(invalid)

    def test_exercise_data_exposes_max_submissions_or_null(self):
        now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
        unlimited = SimpleNamespace(
            id=1,
            offering_id=2,
            title="Sem limite",
            description="",
            open_date=now,
            deadline=now + timedelta(days=1),
        )
        limited = SimpleNamespace(
            id=2,
            offering_id=2,
            title="Com limite",
            description="",
            open_date=now,
            deadline=now + timedelta(days=1),
            submission_limit=SimpleNamespace(max_submissions=4),
        )
        self.assertIsNone(ExerciseData(unlimited).data["max_submissions"])
        self.assertEqual(ExerciseData(limited).data["max_submissions"], 4)

    def test_student_view_serializer_includes_submission_quota_fields(self):
        fields = StudentViewData().fields
        self.assertIn("max_submissions", fields)
        self.assertIn("submissions_used", fields)
        self.assertIn("submissions_remaining", fields)
        self.assertIn("can_submit", fields)

    def test_upload_enforces_limit_but_allows_idempotent_retry(self):
        from apps.core.submissions import enforce_submission_limit

        with (
            patch("apps.core.submissions.exercise_submission_limit", return_value=2),
            patch("apps.core.submissions.LegacySubmission.objects") as mock_subs,
        ):
            mock_subs.filter.return_value.count.return_value = 1
            enforce_submission_limit(10, "aluno@example.com")

            mock_subs.filter.return_value.count.return_value = 2
            with self.assertRaises(ValidationError) as ctx:
                enforce_submission_limit(10, "aluno@example.com")
            self.assertIn("2 tentativas", str(ctx.exception))

        with (
            patch("apps.core.submissions.exercise_submission_limit", return_value=None),
            patch("apps.core.submissions.LegacySubmission.objects") as mock_subs,
        ):
            mock_subs.filter = MagicMock()
            enforce_submission_limit(10, "aluno@example.com")
            mock_subs.filter.assert_not_called()


@pytest.mark.skipif(
    not os.environ.get("RUNCODES_DB_HOST"),
    reason="Requer PostgreSQL legado; aponte RUNCODES_DB_* e use --reuse-db.",
)
class SubmissionLimitIntegrationTests(TestCase):
    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.enterContext(self.settings(RUNCODES_STORAGE_ROOT=storage.name))

        university = LegacyUniversity.objects.create(
            abbreviation="ITA", name="ITA", state="SP"
        )
        course = LegacyCourse.objects.create(
            code="CES12", title="Algoritmos", university_id=university.id
        )
        self.offering = LegacyOffering.objects.create(
            course=course,
            year=2026,
            term=2,
            classroom="T1",
            end_date=date.today() + timedelta(days=30),
            visible_to_enroll=True,
            enrollment_code="LIM123",
            max_students=0,
            max_exercises=0,
        )
        now = timezone.now()
        self.teacher = LegacyUser.objects.create(
            email="prof-limit@example.com",
            name="Prof",
            password="x" * 40,
            type=2,
            creation=now,
            confirmed=True,
            university_id=university.id,
        )
        self.student = LegacyUser.objects.create(
            email="aluno-limit@example.com",
            name="Aluno",
            password="x" * 40,
            type=1,
            creation=now,
            confirmed=True,
            university_id=university.id,
        )
        LegacyEnrollment.objects.create(
            offering=self.offering, user_email=self.teacher, role=2, banned=False
        )
        LegacyEnrollment.objects.create(
            offering=self.offering, user_email=self.student, role=0, banned=False
        )
        self.py_format = LegacyAllowedFile.objects.create(
            name="Python",
            extension="py",
            compilable=False,
            available=True,
        )
        User = get_user_model()
        self.teacher_user = User.objects.create_user(
            username=self.teacher.email, email=self.teacher.email, password="secret"
        )
        self.student_user = User.objects.create_user(
            username=self.student.email, email=self.student.email, password="secret"
        )

    def _create_exercise(self, max_submissions=2):
        now = timezone.now()
        self.client.force_login(self.teacher_user)
        payload = {
            "title": "Exercício com limite",
            "description": "Teste",
            "type": 0,
            "open_date": (now - timedelta(hours=1)).isoformat(),
            "deadline": (now + timedelta(days=1)).isoformat(),
            "show_before_opening": False,
            "markdown": True,
            "public": False,
            "allowed_files": [self.py_format.id],
            "max_submissions": max_submissions,
        }
        response = self.client.post(
            f"/api/v1/offerings/{self.offering.id}/exercises",
            data=payload,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def test_student_submission_limit_lifecycle_and_copy(self):
        exercise_id = self._create_exercise(max_submissions=2)

        # Student sees quota in student-view.
        self.client.force_login(self.student_user)
        view = self.client.get(f"/api/v1/exercises/{exercise_id}/student-view").json()
        self.assertEqual(view["max_submissions"], 2)
        self.assertEqual(view["submissions_used"], 0)
        self.assertEqual(view["submissions_remaining"], 2)
        self.assertTrue(view["can_submit"])

        # First and second submissions succeed.
        attempt1 = str(uuid4())
        r1 = self.client.post(
            f"/api/v1/exercises/{exercise_id}/submissions",
            {"file": SimpleUploadedFile("sol.py", b"print(1)\n"), "attempt": attempt1},
        )
        self.assertEqual(r1.status_code, 201)

        attempt2 = str(uuid4())
        r2 = self.client.post(
            f"/api/v1/exercises/{exercise_id}/submissions",
            {"file": SimpleUploadedFile("sol.py", b"print(2)\n"), "attempt": attempt2},
        )
        self.assertEqual(r2.status_code, 201)

        view_after = self.client.get(
            f"/api/v1/exercises/{exercise_id}/student-view"
        ).json()
        self.assertEqual(view_after["submissions_used"], 2)
        self.assertEqual(view_after["submissions_remaining"], 0)
        self.assertFalse(view_after["can_submit"])

        # Third distinct attempt is rejected.
        r3 = self.client.post(
            f"/api/v1/exercises/{exercise_id}/submissions",
            {
                "file": SimpleUploadedFile("sol.py", b"print(3)\n"),
                "attempt": str(uuid4()),
            },
        )
        self.assertEqual(r3.status_code, 400)

        # Idempotent retry of attempt2 still returns 200 with the same receipt.
        r2_retry = self.client.post(
            f"/api/v1/exercises/{exercise_id}/submissions",
            {"file": SimpleUploadedFile("sol.py", b"print(2)\n"), "attempt": attempt2},
        )
        self.assertEqual(r2_retry.status_code, 200)
        self.assertEqual(r2_retry.json()["id"], r2.json()["id"])

        # Teacher partial PATCH without max_submissions preserves the limit.
        self.client.force_login(self.teacher_user)
        patch_title = self.client.patch(
            f"/api/v1/exercises/{exercise_id}",
            data={"title": "Título novo"},
            content_type="application/json",
        )
        self.assertEqual(patch_title.status_code, 200)
        self.assertEqual(patch_title.json()["max_submissions"], 2)

        # Copying exercise preserves max_submissions.
        now = timezone.now()
        copied = self.client.post(
            f"/api/v1/offerings/{self.offering.id}/teaching/sources",
            data={
                "source_id": exercise_id,
                "open_date": (now - timedelta(hours=1)).isoformat(),
                "deadline": (now + timedelta(days=2)).isoformat(),
            },
            content_type="application/json",
        )
        self.assertEqual(copied.status_code, 201)
        self.assertEqual(copied.json()["max_submissions"], 2)

        # Teacher clears limit -> unlimited again.
        clear = self.client.patch(
            f"/api/v1/exercises/{exercise_id}",
            data={"max_submissions": None},
            content_type="application/json",
        )
        self.assertEqual(clear.status_code, 200)
        self.assertIsNone(clear.json()["max_submissions"])
        self.assertFalse(
            ExerciseSubmissionLimit.objects.filter(exercise_id=exercise_id).exists()
        )
        self.assertEqual(
            LegacySubmission.objects.filter(exercise_id=exercise_id).count(), 2
        )
