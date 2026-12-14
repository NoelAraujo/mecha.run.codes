from django.test import SimpleTestCase


class TeachingRouteTests(SimpleTestCase):
    def test_anonymous_cannot_modify_academic_records(self):
        for path in (
            "administration/universities",
            "administration/courses",
            "teaching/offerings",
            "offerings/1/enrollments",
            "enrollments",
            "offerings/1/exercises",
            "offerings/1/exercise-lists",
            "exercise-lists/1/items",
            "exercise-lists/1/publish",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(f"/api/v1/{path}").status_code, 403)
