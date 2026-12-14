import contextlib
import io
import json
import unittest
from unittest import mock

from runcodes_cli.client import ApiError
from runcodes_cli.main import main

from tests.support import FakeApi


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = FakeApi().start()

    @classmethod
    def tearDownClass(cls):
        cls.api.stop()

    def setUp(self):
        self.api.requests.clear()

    def call(self, *args):
        return main(["--url", self.api.url, "--session", "sessionid=ok", *args])

    def call_capturing(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = self.call(*args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_lists_offerings_as_json(self):
        code, output, _ = self.call_capturing("turmas", "listar", "--json")

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)[0]["id"], 3)

    def test_lists_exercises_and_submissions(self):
        for args in (
            ("exercicios", "listar", "--turma", "3"),
            ("submissoes", "listar", "--exercicio", "7", "--equipe"),
        ):
            code, output, _ = self.call_capturing(*args)

            self.assertEqual(code, 0)
            self.assertTrue(output.strip())

    def test_progress_json_uses_history_statistics(self):
        code, output, _ = self.call_capturing("progresso", "consultar", "--turma", "3", "--json")

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["totals"]["submissions"], 12)
        self.assertEqual(
            self.api.requests[-1], "/api/v1/offerings/3/teaching/statistics/history"
        )

    def test_progress_filters_by_exercise(self):
        code, output, _ = self.call_capturing(
            "progresso", "consultar", "--turma", "3", "--exercicio", "7"
        )

        self.assertEqual(code, 0)
        self.assertEqual(
            self.api.requests[-1],
            "/api/v1/offerings/3/teaching/statistics/history?exercise=7",
        )
        self.assertIn("exercício 7", output)
        self.assertIn("média", output)

    def test_progress_table_shows_totals(self):
        code, output, _ = self.call_capturing("progresso", "consultar", "--turma", "3")

        self.assertEqual(code, 0)
        self.assertIn("turma 3", output)
        self.assertIn("entregas", output)
        self.assertIn("12", output)
        # The per-exercise breakdown is printed when no exercise filter is used.
        self.assertIn("Soma", output)

    def test_exercise_detail_json_and_table(self):
        code, output, _ = self.call_capturing("exercicios", "mostrar", "--id", "7", "--json")

        self.assertEqual(code, 0)
        payload = json.loads(output)
        self.assertEqual(payload["id"], 7)
        self.assertTrue(payload["can_edit"])
        self.assertEqual(self.api.requests[-1], "/api/v1/exercises/7")

        code, output, _ = self.call_capturing("exercicios", "mostrar", "--id", "7")
        self.assertEqual(code, 0)
        self.assertIn("Soma", output)
        self.assertIn("2026-12-01", output)

    def test_submission_detail_json_and_table(self):
        code, output, _ = self.call_capturing("entrega", "mostrar", "--id", "9", "--json")

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["execution"]["runtime"], "python3.13")
        self.assertEqual(self.api.requests[-1], "/api/v1/submissions/9")

        code, output, _ = self.call_capturing("entrega", "mostrar", "--id", "9")
        self.assertEqual(code, 0)
        self.assertIn("Concluída", output)
        self.assertIn("10.00", output)
        self.assertIn("python3.13", output)

    def test_missing_session_exits_with_auth_code(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["--url", self.api.url, "--session", "", "turmas", "listar"])

        self.assertEqual(code, 3)
        self.assertIn("RUNCODES_SESSION", stderr.getvalue())

    def test_forbidden_response_exits_with_auth_code(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(
                ["--url", self.api.url, "--session", "wrong", "turmas", "listar"]
            )

        self.assertEqual(code, 3)
        self.assertIn("Acesso negado", stderr.getvalue())

    def test_expired_session_has_a_clear_message(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(
                [
                    "--url",
                    self.api.url,
                    "--session",
                    "sessionid=expired",
                    "turmas",
                    "listar",
                ]
            )

        self.assertEqual(code, 3)
        self.assertIn("expirada", stderr.getvalue())
        self.assertIn("RUNCODES_SESSION", stderr.getvalue())

    def test_progress_forbidden_explains_the_teacher_requirement(self):
        code, _, stderr = self.call_capturing("progresso", "consultar", "--turma", "99")

        self.assertEqual(code, 3)
        self.assertIn("professor", stderr)
        self.assertIn("administrador", stderr)

    def test_not_found_exits_with_api_code(self):
        code, _, stderr = self.call_capturing("exercicios", "mostrar", "--id", "404")

        self.assertEqual(code, 4)
        self.assertIn("Não encontrado", stderr)

    def test_api_error_from_a_monkeypatched_client_exits_with_api_code(self):
        with mock.patch(
            "runcodes_cli.resources.progress",
            side_effect=ApiError(500, "falha simulada"),
        ):
            code, _, stderr = self.call_capturing("progresso", "consultar", "--turma", "3")

        self.assertEqual(code, 4)
        self.assertIn("500", stderr)
        self.assertIn("falha simulada", stderr)


if __name__ == "__main__":
    unittest.main()
