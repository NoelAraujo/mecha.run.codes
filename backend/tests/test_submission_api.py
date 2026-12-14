from django.test import SimpleTestCase


class SubmissionApiTests(SimpleTestCase):
    def test_anonymous_upload_requires_login(self):
        response = self.client.post("/api/v1/exercises/1/submissions")
        self.assertEqual(response.status_code, 403)
