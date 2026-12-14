from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.core.access import OfferingAccess


class OfferingAccessTests(SimpleTestCase):
    def test_student_can_read_own_submission_only(self):
        access = OfferingAccess(email="student@example.invalid", role=0)
        self.assertTrue(
            access.can_read_submission(SimpleNamespace(user_email_id=access.email))
        )
        self.assertFalse(
            access.can_read_submission(
                SimpleNamespace(user_email_id="other@example.invalid")
            )
        )

    def test_monitor_and_teacher_can_read_other_submissions(self):
        for role in (1, 2):
            with self.subTest(role=role):
                access = OfferingAccess(email="staff@example.invalid", role=role)
                self.assertTrue(
                    access.can_read_submission(
                        SimpleNamespace(user_email_id="student@example.invalid")
                    )
                )

    def test_removed_or_missing_enrollment_cannot_read_even_own_submission(self):
        access = OfferingAccess(email="student@example.invalid", role=None)
        self.assertFalse(
            access.can_read_submission(SimpleNamespace(user_email_id=access.email))
        )

    def test_administrator_does_not_need_an_enrollment(self):
        access = OfferingAccess(email="admin@example.invalid", role=None, is_admin=True)
        self.assertTrue(
            access.can_read_submission(
                SimpleNamespace(user_email_id="student@example.invalid")
            )
        )
