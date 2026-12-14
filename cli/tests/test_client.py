import tempfile
import unittest
from pathlib import Path

from runcodes_cli.client import ApiClient, ApiError, filename_from_disposition

from tests.support import PASSWORD, SESSION_VALUE, FakeApi


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi().start()
        self.addCleanup(self.api.stop)

    def client(self, session="sessionid=ok") -> ApiClient:
        return ApiClient(self.api.url, session)

    def test_post_uses_csrf_from_cookie_without_fetching(self):
        client = self.client("sessionid=ok; csrftoken=abc")

        payload = client.post(
            "/exercises/7/teaching/archive", data={"archived": True}
        )

        self.assertEqual(payload, {"archived": True})
        self.assertNotIn("/api/v1/session/csrf", self.api.requests)
        call = self.api.calls[-1]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["csrf"], "abc")
        self.assertIn("csrftoken=abc", call["cookie"])

    def test_post_fetches_csrf_and_keeps_the_cookie(self):
        client = self.client("sessionid=ok")

        client.post("/exercises/7/teaching/archive", data={"archived": True})

        self.assertEqual(self.api.calls[0]["method"], "GET")
        self.assertEqual(self.api.calls[0]["path"], "/api/v1/session/csrf")
        call = self.api.calls[-1]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["csrf"], self.api.csrf_token)
        self.assertIn(f"csrftoken={self.api.csrf_token}", call["cookie"])
        self.assertIn(SESSION_VALUE, call["cookie"])

    def test_write_is_not_sent_when_csrf_is_unavailable(self):
        api = FakeApi(csrf_available=False).start()
        self.addCleanup(api.stop)
        client = ApiClient(api.url, "sessionid=ok")

        with self.assertRaises(ApiError) as raised:
            client.post("/exercises/7/teaching/archive", data={"archived": True})

        self.assertEqual(raised.exception.status, 403)
        self.assertIn("CSRF", str(raised.exception))
        self.assertEqual(
            [call["method"] for call in api.calls], ["GET"]
        )
        self.assertNotIn(
            "/api/v1/exercises/7/teaching/archive", api.requests
        )

    def test_multipart_upload_sends_filename_and_content(self):
        client = self.client("sessionid=ok; csrftoken=abc")

        payload = client.post(
            "/exercises/7/teaching/cases/import",
            files={"file": ("casos.csv", b"input,output\n1 2,3\n")},
        )

        self.assertEqual(payload["status"], "queued")
        call = self.api.calls[-1]
        self.assertTrue(call["content_type"].startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="file"; filename="casos.csv"', call["body"])
        self.assertIn(b"input,output", call["body"])
        self.assertIn(b"1 2,3", call["body"])

    def test_download_uses_content_disposition_inside_a_directory(self):
        client = self.client()
        with tempfile.TemporaryDirectory() as directory:
            downloaded = client.download(
                "/exercises/7/teaching/results.csv", directory
            )

            self.assertEqual(downloaded.filename, "exercise-7.csv")
            self.assertEqual(downloaded.path, str(Path(directory) / "exercise-7.csv"))
            self.assertTrue((Path(directory) / "exercise-7.csv").exists())
            self.assertEqual(
                (Path(directory) / "exercise-7.csv").read_bytes(),
                downloaded.data,
            )
            self.assertIn(b"submission,email", downloaded.data)

    def test_download_to_explicit_path(self):
        client = self.client()
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "notas.csv"

            downloaded = client.download(
                "/exercises/7/teaching/results.csv", target
            )

            self.assertEqual(downloaded.path, str(target))
            self.assertTrue(target.exists())
            self.assertEqual(target.read_bytes(), downloaded.data)

    def test_delete_204_returns_none(self):
        client = self.client("sessionid=ok; csrftoken=abc")

        result = client.delete("/exercises/7/teaching/auxiliary/5")

        self.assertIsNone(result)
        self.assertEqual(self.api.calls[-1]["method"], "DELETE")

    def test_api_error_keeps_status_and_detail(self):
        client = self.client()

        with self.assertRaises(ApiError) as raised:
            client.get(
                "/offerings/3/teaching/statistics/history",
                params={"exercise": 8},
            )

        self.assertEqual(raised.exception.status, 400)
        self.assertEqual(raised.exception.payload, {"detail": "exercício inválido"})
        self.assertIn("exercício inválido", str(raised.exception))

    def test_network_failure_uses_status_zero(self):
        api = FakeApi().start()
        url = api.url
        api.stop()
        client = ApiClient(url, "sessionid=ok")

        with self.assertRaises(ApiError) as raised:
            client.get("/offerings")

        self.assertEqual(raised.exception.status, 0)
        self.assertIn("Não foi possível acessar a API", str(raised.exception))

    def test_login_keeps_only_the_cookie_and_logout_clears_it(self):
        client = ApiClient(self.api.url, "")

        result = client.login(self.api.server.email, PASSWORD)

        self.assertEqual(result["email"], self.api.server.email)
        self.assertIn("sessionid=ok", client.session)
        self.assertIn("csrftoken=", client.session)
        self.assertNotIn(PASSWORD, client.session)
        login_call = next(
            call for call in self.api.calls if call["path"] == "/api/v1/session/login"
        )
        self.assertEqual(login_call["json"]["email"], self.api.server.email)
        self.assertEqual(login_call["json"]["password"], PASSWORD)

        client.logout()

        self.assertEqual(client.session, "")
        self.assertTrue(
            any(
                call["path"] == "/api/v1/session/logout"
                for call in self.api.calls
            )
        )

    def test_json_patch_sets_content_type_and_body(self):
        client = self.client("sessionid=ok; csrftoken=abc")

        client.patch(
            "/teaching/offerings/3", data={"year": 2027, "classroom": "Nova"}
        )

        call = self.api.calls[-1]
        self.assertEqual(call["method"], "PATCH")
        self.assertTrue(call["content_type"].startswith("application/json"))
        self.assertEqual(call["json"], {"year": 2027, "classroom": "Nova"})

    def test_filename_from_content_disposition(self):
        self.assertEqual(
            filename_from_disposition('attachment; filename="exercise-7.csv"'),
            "exercise-7.csv",
        )
        self.assertEqual(
            filename_from_disposition(
                "attachment; filename*=UTF-8''relat%C3%B3rio.csv"
            ),
            "relatório.csv",
        )
        self.assertIsNone(filename_from_disposition(None))


if __name__ == "__main__":
    unittest.main()
