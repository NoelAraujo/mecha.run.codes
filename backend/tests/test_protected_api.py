from django.test import SimpleTestCase


class ProtectedApiTests(SimpleTestCase):
    def test_anonymous_cannot_access_academic_data(self):
        for path in (
            "offerings/1",
            "exercises/1",
            "submissions/1",
            "submissions/1/file",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f"/api/v1/{path}").status_code, 403)
