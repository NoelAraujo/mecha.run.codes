import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

from runcodes_cli.main import main

from tests.support import EMAIL, PASSWORD, FakeApi


class TeacherCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = FakeApi().start()

    @classmethod
    def tearDownClass(cls):
        cls.api.stop()

    def setUp(self):
        self.api.requests.clear()
        self.api.calls.clear()

    def use_api(self, api: FakeApi) -> FakeApi:
        api.start()
        self.addCleanup(api.stop)
        return api

    def call(self, *args, url=None):
        return main(
            ["--url", url or self.api.url, "--session", "sessionid=ok", *args]
        )

    def capture(self, *args, url=None):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = self.call(*args, url=url)
        return code, stdout.getvalue(), stderr.getvalue()

    def last_call(self, method=None, path=None):
        for call in reversed(self.api.calls):
            if method and call["method"] != method:
                continue
            if path and not call["path"].startswith(path):
                continue
            return call
        self.fail(f"chamada não encontrada: {method} {path}")

    # ------------------------------------------------------------------ turmas

    def test_turmas_mostrar_e_participantes(self):
        code, output, _ = self.capture("turmas", "mostrar", "--id", "3", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["id"], 3)
        self.assertEqual(
            self.api.requests[-1], "/api/v1/teaching/offerings/3"
        )

        code, output, _ = self.capture(
            "turmas", "participantes", "--id", "3", "--json"
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(output)), 2)
        self.assertEqual(
            self.api.requests[-1], "/api/v1/offerings/3/enrollments"
        )

    def test_turmas_adiciona_participante_e_configura(self):
        code, output, _ = self.capture(
            "turmas",
            "participantes",
            "--id",
            "3",
            "--adicionar",
            "--email",
            "novo@example.invalid",
            "--papel",
            "1",
        )
        self.assertEqual(code, 0)
        self.assertIn("monitor", output)
        call = self.last_call("POST", "/api/v1/offerings/3/enrollments")
        self.assertEqual(
            call["json"],
            {"email": "novo@example.invalid", "role": 1, "banned": False},
        )

        code, _, _ = self.capture(
            "turmas", "config", "--id", "3", "--ano", "2027", "--sala", "Nova"
        )
        self.assertEqual(code, 0)
        call = self.last_call("PATCH", "/api/v1/teaching/offerings/3")
        self.assertEqual(call["json"], {"year": 2027, "classroom": "Nova"})

    def test_turmas_email_envia_e_consulta_outbox(self):
        code, _, _ = self.capture(
            "turmas",
            "email",
            "--id",
            "3",
            "--assunto",
            "Aviso",
            "--mensagem",
            "Olá turma",
        )
        self.assertEqual(code, 0)
        call = self.last_call("POST", "/api/v1/offerings/3/teaching/mail")
        self.assertEqual(call["json"], {"subject": "Aviso", "message": "Olá turma"})

        code, output, _ = self.capture(
            "turmas", "email", "--id", "3", "--outbox"
        )
        self.assertEqual(code, 0)
        self.assertIn("SMTP configurado: não", output)
        self.assertIn("Aviso", output)

        code, _, stderr = self.capture("turmas", "email", "--id", "3")
        self.assertEqual(code, 2)
        self.assertIn("--assunto", stderr)

    # -------------------------------------------------------------- exercicios

    def test_exercicios_listagens(self):
        for args in (
            ("exercicios", "listar", "--turma", "3"),
            ("exercicios", "listar", "--turma", "3", "--arquivados"),
            ("exercicios", "mostrar", "--id", "7"),
            ("exercicios", "mostrar", "--id", "7", "--config"),
            ("exercicios", "fontes", "--turma", "3"),
            ("exercicios", "formatos", "--turma", "3"),
        ):
            code, output, stderr = self.capture(*args)
            self.assertEqual(code, 0, stderr)
            self.assertTrue(output.strip())

        self.assertIn(
            "/api/v1/offerings/3/teaching/archived", self.api.requests
        )
        self.assertIn("/api/v1/exercises/7/teaching/config", self.api.requests)
        self.assertIn(
            "/api/v1/offerings/3/teaching/formats", self.api.requests
        )

    def test_exercicios_cria_edita_arquiva_e_restaura(self):
        code, output, stderr = self.capture(
            "exercicios",
            "criar",
            "--turma",
            "3",
            "--titulo",
            "Novo",
            "--abertura",
            "2026-11-01T12:00",
            "--prazo",
            "2026-12-01T12:00",
            "--formatos",
            "1,3",
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("12", output)
        call = self.last_call("POST", "/api/v1/offerings/3/exercises")
        self.assertEqual(call["json"]["title"], "Novo")
        self.assertEqual(call["json"]["allowed_files"], [1, 3])
        self.assertEqual(call["json"]["open_date"], "2026-11-01T12:00:00")
        # The model serializer requires ``type``; the CLI defaults to automatic.
        self.assertEqual(call["json"]["type"], 0)

        code, _, _ = self.capture(
            "exercicios", "editar", "--id", "7", "--titulo", "Renomeado"
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_call("PATCH", "/api/v1/exercises/7")["json"],
            {"title": "Renomeado"},
        )

        code, _, stderr = self.capture(
            "exercicios", "editar", "--id", "7", "--limite-submissoes", "5"
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            self.last_call("PATCH", "/api/v1/exercises/7")["json"],
            {"max_submissions": 5},
        )

        code, _, stderr = self.capture(
            "exercicios", "editar", "--id", "7", "--sem-limite-submissoes"
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            self.last_call("PATCH", "/api/v1/exercises/7")["json"],
            {"max_submissions": None},
        )

        code, _, _ = self.capture(
            "exercicios", "editar", "--id", "7", "--limite-submissoes", "0"
        )
        self.assertNotEqual(code, 0)

        code, output, _ = self.capture("exercicios", "arquivar", "--id", "7")
        self.assertEqual(code, 0)
        self.assertIn("arquivado", output)
        self.assertEqual(
            self.last_call(
                "POST", "/api/v1/exercises/7/teaching/archive"
            )["json"],
            {"archived": True},
        )

        code, output, _ = self.capture("exercicios", "restaurar", "--id", "7")
        self.assertEqual(code, 0)
        self.assertIn("restaurado", output)
        self.assertEqual(
            self.last_call(
                "POST", "/api/v1/exercises/7/teaching/archive"
            )["json"],
            {"archived": False},
        )

    def test_exercicios_copia_da_turma(self):
        code, output, stderr = self.capture(
            "exercicios",
            "copiar",
            "--turma",
            "3",
            "--origem",
            "9",
            "--abertura",
            "2026-11-01T12:00",
            "--prazo",
            "2026-12-01T12:00",
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("13", output)
        call = self.last_call("POST", "/api/v1/offerings/3/teaching/sources")
        self.assertEqual(call["json"]["source_id"], 9)
        self.assertEqual(call["json"]["open_date"], "2026-11-01T12:00:00")

    def test_exercicio_com_data_invalida_sai_com_codigo_de_uso(self):
        code, _, stderr = self.capture(
            "exercicios",
            "editar",
            "--id",
            "7",
            "--prazo",
            "ontem",
        )
        self.assertEqual(code, 2)
        self.assertIn("Data inválida", stderr)
        self.assertNotIn(
            "PATCH", [call["method"] for call in self.api.calls]
        )

    # -------------------------------------------------------------------- casos

    def test_casos_lista_cria_edita_e_remove(self):
        code, output, _ = self.capture("casos", "listar", "--exercicio", "7")
        self.assertEqual(code, 0)
        self.assertIn("tempo", output)

        code, output, stderr = self.capture(
            "casos",
            "criar",
            "--exercicio",
            "7",
            "--entrada",
            "1 2",
            "--saida",
            "3",
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("11", output)
        call = self.last_call("POST", "/api/v1/exercises/7/teaching/cases")
        self.assertEqual(
            call["json"], {"cases": [{"input": "1 2", "output": "3"}]}
        )

        code, _, _ = self.capture(
            "casos",
            "editar",
            "--exercicio",
            "7",
            "--caso",
            "11",
            "--segundos",
            "5",
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_call(
                "PATCH", "/api/v1/exercises/7/teaching/cases/11"
            )["json"],
            {"seconds": 5},
        )

        code, output, _ = self.capture(
            "casos", "remover", "--exercicio", "7", "--caso", "11"
        )
        self.assertEqual(code, 0)
        self.assertIn("removido", output)

    def test_casos_saida_binaria_vira_base64(self):
        code, _, stderr = self.capture(
            "casos",
            "criar",
            "--exercicio",
            "7",
            "--entrada",
            "x",
            "--saida",
            "abc",
            "--saida-tipo",
            "3",
        )
        self.assertEqual(code, 0, stderr)
        call = self.last_call("POST", "/api/v1/exercises/7/teaching/cases")
        self.assertEqual(
            call["json"]["cases"][0]["output_base64"], "YWJj"
        )

    def test_casos_importa_csv_texto_e_zip(self):
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "casos.csv"
            csv_path.write_text("input,output\n1 2,3\n", encoding="utf-8")

            code, output, stderr = self.capture(
                "casos", "importar", "--exercicio", "7", "--file", str(csv_path)
            )
            self.assertEqual(code, 0, stderr)
            self.assertIn("job 4", output)
            call = self.last_call(
                "POST", "/api/v1/exercises/7/teaching/cases/import"
            )
            self.assertIn(b'filename="casos.csv"', call["body"])
            self.assertIn(b"input,output", call["body"])

            zip_path = Path(directory) / "casos.zip"
            with ZipFile(zip_path, "w") as archive:
                archive.writestr("entrada.csv", "input,output\n4 5,9\n")
            code, _, stderr = self.capture(
                "casos", "importar", "--exercicio", "7", "--file", str(zip_path)
            )
            self.assertEqual(code, 0, stderr)
            call = self.last_call(
                "POST", "/api/v1/exercises/7/teaching/cases/import"
            )
            self.assertIn(b"entrada.csv", call["body"])
            self.assertIn(b"4 5,9", call["body"])

        code, _, stderr = self.capture(
            "casos",
            "importar",
            "--exercicio",
            "7",
            "--texto",
            "input,output\n1,2\n",
        )
        self.assertEqual(code, 0, stderr)
        call = self.last_call(
            "POST", "/api/v1/exercises/7/teaching/cases/import"
        )
        self.assertIn(b"input,output", call["body"])

    def test_casos_importa_zip_com_entrada_e_saida_por_arquivo(self):
        with tempfile.TemporaryDirectory() as directory:
            zip_path = Path(directory) / "casos-arquivo.zip"
            with ZipFile(zip_path, "w") as archive:
                archive.writestr("testes/1.in", "stdin\n")
                archive.writestr("testes/1.out", "stdout\n")
                archive.writestr("testes/2.input/entrada.txt", "arquivo\n")
                archive.writestr("testes/2.out", "stdout do arquivo\n")
                archive.writestr("testes/3.in", "stdin para arquivo\n")
                archive.writestr("testes/3.expected/resultado.txt", "arquivo esperado\n")
                archive.writestr("testes/4.input/dados.csv", "a,b\n")
                archive.writestr("testes/4.expected/resultado.csv", "a,b\n1,2\n")

            code, output, stderr = self.capture(
                "casos", "importar", "--exercicio", "7", "--file", str(zip_path), "--json"
            )

        self.assertEqual(code, 0, stderr)
        self.assertIn('"ids"', output)
        call = self.last_call("POST", "/api/v1/exercises/7/teaching/cases")
        rows = call["json"]["cases"]
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0], {"input": "stdin\n", "output": "stdout\n"})
        self.assertEqual(
            rows[1],
            {
                "input_type": 2,
                "input_filename": "entrada.txt",
                "input_base64": "YXJxdWl2bwo=",
                "output": "stdout do arquivo\n",
            },
        )
        self.assertEqual(
            rows[2],
            {
                "input": "stdin para arquivo\n",
                "output_type": 4,
                "output_filename": "resultado.txt",
                "output_base64": "YXJxdWl2byBlc3BlcmFkbwo=",
            },
        )
        self.assertEqual(
            rows[3],
            {
                "input_type": 2,
                "input_filename": "dados.csv",
                "input_base64": "YSxiCg==",
                "output_type": 4,
                "output_filename": "resultado.csv",
                "output_base64": "YSxiCjEsMgo=",
            },
        )

    # --------------------------------------------------------------- submissoes

    def test_submissoes_lista_mostra_e_casos(self):
        for args in (
            ("submissoes", "listar", "--exercicio", "7", "--equipe"),
            ("submissoes", "mostrar", "--id", "9"),
            ("submissoes", "casos", "--id", "9"),
            ("entrega", "mostrar", "--id", "9"),
        ):
            code, output, stderr = self.capture(*args)
            self.assertEqual(code, 0, stderr)
            self.assertTrue(output.strip())

        code, output, _ = self.capture("submissoes", "mostrar", "--id", "9")
        self.assertIn("Concluída", output)
        self.assertIn("python3.13", output)

    def test_submissoes_reprocessa_nota_e_comentarios(self):
        code, output, _ = self.capture(
            "submissoes", "reprocessar", "--id", "9"
        )
        self.assertEqual(code, 0)
        self.assertIn("reenfileirada", output)

        code, output, _ = self.capture(
            "submissoes", "reprocessar-todas", "--exercicio", "7"
        )
        self.assertEqual(code, 0)
        self.assertIn("job 3", output)
        self.assertEqual(
            self.last_call(
                "POST", "/api/v1/exercises/7/teaching/jobs"
            )["json"],
            {"kind": "regrade"},
        )

        code, output, _ = self.capture(
            "submissoes", "nota", "--id", "9", "--nota", "9.5"
        )
        self.assertEqual(code, 0)
        call = self.last_call(
            "PATCH", "/api/v1/submissions/9/teaching/grade"
        )
        self.assertEqual(call["json"], {"score": 9.5})

        code, output, _ = self.capture(
            "submissoes",
            "nota",
            "--id",
            "9",
            "--nota",
            "8",
            "--razao",
            "Acertos parciais",
        )
        self.assertEqual(code, 0)
        self.assertIn("justificativa", output)
        comment = self.last_call("POST", "/api/v1/submissions/9/comments")
        self.assertEqual(comment["json"], {"text": "Acertos parciais"})

        code, output, _ = self.capture("submissoes", "comentarios", "--id", "9")
        self.assertEqual(code, 0)
        self.assertIn("Bom trabalho", output)

        code, output, _ = self.capture(
            "submissoes", "comentar", "--id", "9", "--texto", "Novo"
        )
        self.assertEqual(code, 0)
        self.assertIn("Comentário 2", output)

    # ---------------------------------------------------------------- referencia

    def test_referencia_validar_acompanha_ate_sucesso(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "referencia.py"
            source.write_bytes(b"print('oi')\n")
            code, output, stderr = self.capture(
                "referencia",
                "validar",
                "--exercicio",
                "7",
                "--file",
                str(source),
                "--intervalo",
                "0",
                "--json",
            )
        self.assertEqual(code, 0, stderr)
        payload = json.loads(output)
        self.assertEqual(payload["execucao"]["status"], "succeeded")
        self.assertTrue(
            any(
                call["path"] == "/api/v1/exercises/7/teaching/reference-preflight"
                for call in self.api.calls
            )
        )
        self.assertTrue(
            any(
                call["method"] == "POST"
                and call["path"] == "/api/v1/exercises/7/teaching/reference-runs"
                for call in self.api.calls
            )
        )

    def test_referencia_falha_retorna_codigo_de_api(self):
        api = self.use_api(FakeApi(reference_statuses=("failed",)))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "referencia.py"
            source.write_bytes(b"x")
            code, _output, stderr = self.capture(
                "referencia",
                "validar",
                "--exercicio",
                "7",
                "--file",
                str(source),
                "--intervalo",
                "0",
                url=api.url,
            )
        self.assertEqual(code, 4)
        self.assertIn("failed", stderr)
        self.assertIn("falha simulada", stderr)

    def test_referencia_timeout_retorna_codigo_seis(self):
        api = self.use_api(FakeApi(reference_statuses=("running",)))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "referencia.py"
            source.write_bytes(b"x")
            code, _, stderr = self.capture(
                "referencia",
                "validar",
                "--exercicio",
                "7",
                "--file",
                str(source),
                "--tempo-limite",
                "0",
                "--intervalo",
                "0",
                url=api.url,
            )
        self.assertEqual(code, 6)
        self.assertIn("não terminou", stderr)

    # ------------------------------------------------------------------ exportar

    def test_exportar_notas_e_entregas(self):
        with tempfile.TemporaryDirectory() as directory:
            code, output, stderr = self.capture(
                "exportar", "notas", "--exercicio", "7", "--out", directory
            )
            self.assertEqual(code, 0, stderr)
            self.assertIn("exercise-7.csv", output)
            self.assertTrue((Path(directory) / "exercise-7.csv").exists())

            code, output, _ = self.capture(
                "exportar", "entregas", "--exercicio", "7", "--out", directory
            )
            self.assertEqual(code, 0)
            self.assertIn("exercise-7.zip", output)
            self.assertTrue((Path(directory) / "exercise-7.zip").exists())

    # -------------------------------------------------------------------- listas

    def test_listas_crud_e_publicacao(self):
        for args in (
            ("listas", "listar", "--turma", "3"),
            ("listas", "mostrar", "--id", "1"),
        ):
            code, output, stderr = self.capture(*args)
            self.assertEqual(code, 0, stderr)
            self.assertIn("Lista 1", output)

        code, _, _ = self.capture(
            "listas",
            "criar",
            "--turma",
            "3",
            "--titulo",
            "Nova",
            "--abertura",
            "2026-11-01T12:00",
            "--prazo",
            "2026-12-01T12:00",
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_call("POST", "/api/v1/offerings/3/exercise-lists")[
                "json"
            ]["title"],
            "Nova",
        )

        code, _, _ = self.capture(
            "listas", "editar", "--id", "1", "--titulo", "Editada", "--revisao", "1"
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_call("PATCH", "/api/v1/exercise-lists/1")["json"],
            {"title": "Editada", "expected_revision": 1},
        )

        code, _, _ = self.capture(
            "listas", "adicionar", "--id", "1", "--exercicio", "7", "--revisao", "1"
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_call("POST", "/api/v1/exercise-lists/1/items")["json"],
            {"exercise_id": 7, "expected_revision": 1},
        )

        code, _, _ = self.capture(
            "listas", "adicionar", "--id", "1", "--sequencia", "7,8"
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_call("PUT", "/api/v1/exercise-lists/1/items")["json"],
            {"exercise_ids": [7, 8]},
        )

        code, _, _ = self.capture(
            "listas", "publicar", "--id", "1", "--revisao", "1"
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_call("POST", "/api/v1/exercise-lists/1/publish")["json"],
            {"expected_revision": 1},
        )

        code, _, _ = self.capture(
            "listas", "remover", "--id", "1", "--exercicio", "7", "--revisao", "1"
        )
        self.assertEqual(code, 0)
        self.assertTrue(
            any(
                call["method"] == "DELETE"
                and call["path"].startswith(
                    "/api/v1/exercise-lists/1/items/7"
                )
                for call in self.api.calls
            )
        )

        code, _, _ = self.capture("listas", "remover", "--id", "1")
        self.assertEqual(code, 0)
        self.assertTrue(
            any(
                call["method"] == "DELETE"
                and call["path"] == "/api/v1/exercise-lists/1"
                for call in self.api.calls
            )
        )

    # -------------------------------------------------------------------- anexos

    def test_anexos_lista_envia_baixa_e_remove(self):
        code, output, _ = self.capture("anexos", "listar", "--exercicio", "7")
        self.assertEqual(code, 0)
        self.assertIn("anexo.txt", output)

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "anexo.txt"
            source.write_text("conteudo\n", encoding="utf-8")
            code, output, _ = self.capture(
                "anexos", "enviar", "--exercicio", "7", "--file", str(source)
            )
            self.assertEqual(code, 0)
            self.assertIn("anexo.txt", output)
            call = self.last_call(
                "POST", "/api/v1/exercises/7/teaching/auxiliary"
            )
            self.assertIn(b'filename="anexo.txt"', call["body"])

            code, output, _ = self.capture(
                "anexos",
                "baixar",
                "--exercicio",
                "7",
                "--id",
                "5",
                "--out",
                directory,
            )
            self.assertEqual(code, 0)
            self.assertIn("anexo.txt", output)
            self.assertTrue((Path(directory) / "anexo.txt").exists())

        code, output, _ = self.capture(
            "anexos", "remover", "--exercicio", "7", "--id", "5"
        )
        self.assertEqual(code, 0)
        self.assertIn("removido", output)

    # ---------------------------------------------------------------- biblioteca

    def test_biblioteca_lista_copia_ofertas_e_formatos(self):
        code, output, _ = self.capture(
            "biblioteca",
            "listar",
            "--busca",
            "Soma",
            "--extensao",
            "c,py",
            "--turma",
            "3",
        )
        self.assertEqual(code, 0)
        self.assertIn("Público", output)
        self.assertIn("search=Soma", self.api.requests[-1])
        self.assertIn("extension=c%2Cpy", self.api.requests[-1])
        self.assertIn("offering=3", self.api.requests[-1])

        code, output, _ = self.capture(
            "biblioteca",
            "copiar",
            "--exercicio",
            "8",
            "--turma",
            "3",
            "--abertura",
            "2026-11-01T12:00",
            "--prazo",
            "2026-12-01T12:00",
        )
        self.assertEqual(code, 0)
        self.assertIn("14", output)
        call = self.last_call("POST", "/api/v1/library/exercises/8/copy")
        self.assertEqual(call["json"]["offering_id"], 3)

        for args in (
            ("biblioteca", "ofertas"),
            ("biblioteca", "formatos"),
        ):
            code, output, stderr = self.capture(*args)
            self.assertEqual(code, 0, stderr)
            self.assertTrue(output.strip())

    # ----------------------------------------------------------------------- api

    def test_api_escape_hatch(self):
        code, output, stderr = self.capture(
            "api", "GET", "/offerings/3/exercises", "--json"
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(json.loads(output)[0]["id"], 7)

        code, output, _ = self.capture(
            "api",
            "POST",
            "/exercises/7/teaching/archive",
            "--data",
            '{"archived": true}',
            "--json",
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output), {"archived": True})

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "casos.csv"
            source.write_text("input,output\n1,2\n", encoding="utf-8")
            code, output, _ = self.capture(
                "api",
                "POST",
                "/exercises/7/teaching/cases/import",
                "--file",
                f"file={source}",
                "--json",
            )
            self.assertEqual(code, 0)
            call = self.last_call(
                "POST", "/api/v1/exercises/7/teaching/cases/import"
            )
            self.assertIn(b"input,output", call["body"])

            code, output, _ = self.capture(
                "api",
                "GET",
                "/exercises/7/teaching/results.csv",
                "--out",
                directory,
            )
            self.assertEqual(code, 0)
            self.assertTrue((Path(directory) / "exercise-7.csv").exists())

        code, _, stderr = self.capture(
            "api", "POST", "/exercises/7/teaching/archive", "--data", "{nao}"
        )
        self.assertEqual(code, 2)
        self.assertIn("JSON", stderr)

    def test_escrita_sem_csrf_nao_acontece(self):
        api = self.use_api(FakeApi(csrf_available=False))
        code, _, stderr = self.capture(
            "exercicios", "arquivar", "--id", "7", url=api.url
        )

        self.assertEqual(code, 3)
        self.assertIn("CSRF", stderr)
        self.assertFalse(
            any(
                call["method"] == "POST"
                and call["path"] == "/api/v1/exercises/7/teaching/archive"
                for call in api.calls
            )
        )

    # ---------------------------------------------------------- login / logout

    def login(self, path: Path, password: str = PASSWORD, email: str = EMAIL):
        with mock.patch(
            "runcodes_cli.main.getpass.getpass", return_value=password
        ):
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(
                stderr
            ):
                code = main(
                    [
                        "--url",
                        self.api.url,
                        "--session-file",
                        str(path),
                        "login",
                        "--email",
                        email,
                        "--json",
                    ]
                )
        return code, stdout.getvalue(), stderr.getvalue()

    def test_login_salva_somente_cookie_com_modo_0600(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runcodes" / "session"
            code, output, stderr = self.login(path)

            self.assertEqual(code, 0, stderr)
            self.assertTrue(path.exists())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            content = path.read_text(encoding="utf-8")
            self.assertIn("sessionid=", content)
            self.assertIn("csrftoken=", content)
            self.assertNotIn(PASSWORD, content)
            self.assertNotIn(PASSWORD, output)
            self.assertNotIn(PASSWORD, stderr)
            self.assertNotIn("sessionid", output.split('"sessao_salva"')[0])

            # A sessão salva é usada quando não há --session/ambiente.
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(
                stderr
            ):
                code = main(
                    [
                        "--url",
                        self.api.url,
                        "--session-file",
                        str(path),
                        "whoami",
                        "--json",
                    ]
                )
            self.assertEqual(code, 0, stderr)
            self.assertEqual(
                json.loads(stdout.getvalue())["email"], "a@example.invalid"
            )

    def test_runcoes_session_sobrepoe_arquivo(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session"
            path.write_text("sessionid=wrong\n", encoding="utf-8")
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.dict(
                os.environ, {"RUNCODES_SESSION": "sessionid=ok"}, clear=False
            ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(
                stderr
            ):
                code = main(
                    [
                        "--url",
                        self.api.url,
                        "--session-file",
                        str(path),
                        "turmas",
                        "listar",
                        "--json",
                    ]
                )
            self.assertEqual(code, 0, stderr)
            self.assertIn("sessionid=ok", self.api.calls[-1]["cookie"])

    def test_login_invalido_nao_grava_arquivo(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session"
            code, output, stderr = self.login(path, password="errada")

            self.assertEqual(code, 3)
            self.assertFalse(path.exists())
            self.assertIn("inválidos", stderr)
            self.assertNotIn("errada", output + stderr)

    def test_logout_chama_api_e_remove_arquivo(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session"
            code, _, stderr = self.login(path)
            self.assertEqual(code, 0, stderr)

            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(
                stderr
            ):
                code = main(
                    [
                        "--url",
                        self.api.url,
                        "--session-file",
                        str(path),
                        "logout",
                        "--json",
                    ]
                )

            self.assertEqual(code, 0, stderr)
            self.assertFalse(path.exists())
            self.assertEqual(
                json.loads(stdout.getvalue()),
                {"sessao_encerrada": True, "arquivo_removido": True},
            )
            self.assertTrue(
                any(
                    call["path"] == "/api/v1/session/logout"
                    for call in self.api.calls
                )
            )

    def test_login_sem_csrf_nao_salva_arquivo(self):
        api = self.use_api(FakeApi(csrf_available=False))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session"
            with mock.patch(
                "runcodes_cli.main.getpass.getpass", return_value=PASSWORD
            ):
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(
                    stdout
                ), contextlib.redirect_stderr(stderr):
                    code = main(
                        [
                            "--url",
                            api.url,
                            "--session-file",
                            str(path),
                            "login",
                            "--email",
                            EMAIL,
                        ]
                    )
            self.assertEqual(code, 3)
            self.assertFalse(path.exists())
            self.assertIn("CSRF", stderr.getvalue())
            self.assertNotIn(
                "/api/v1/session/login", [call["path"] for call in api.calls]
            )

    def test_logout_com_api_fora_ainda_remove_arquivo(self):
        api = self.use_api(FakeApi())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session"
            with mock.patch(
                "runcodes_cli.main.getpass.getpass", return_value=PASSWORD
            ), contextlib.redirect_stdout(
                io.StringIO()
            ), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(
                    main(
                        [
                            "--url",
                            api.url,
                            "--session-file",
                            str(path),
                            "login",
                            "--email",
                            EMAIL,
                        ]
                    ),
                    0,
                )
            self.assertTrue(path.exists())
            api.stop()
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(
                stderr
            ):
                code = main(
                    [
                        "--url",
                        api.url,
                        "--session-file",
                        str(path),
                        "logout",
                    ]
                )
            self.assertEqual(code, 5)
            self.assertFalse(path.exists())
            self.assertIn("removido mesmo assim", stderr.getvalue())

    def test_logout_sem_sessao_sai_com_codigo_de_autenticacao(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session"
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.dict(
                os.environ, {"RUNCODES_SESSION": ""}, clear=False
            ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(
                stderr
            ):
                code = main(
                    [
                        "--url",
                        self.api.url,
                        "--session-file",
                        str(path),
                        "logout",
                    ]
                )
            self.assertEqual(code, 3)
            self.assertIn("Nenhuma sessão", stderr.getvalue())

    def test_casos_criar_e_editar_envia_peso(self):
        code, _, _ = self.capture(
            "casos",
            "criar",
            "--exercicio",
            "7",
            "--entrada",
            "1 2\n",
            "--saida",
            "3\n",
            "--peso",
            "4",
        )
        self.assertEqual(code, 0)
        call = self.last_call("POST", "/api/v1/exercises/7/teaching/cases")
        self.assertEqual(call["json"]["cases"][0]["weight"], 4)

        code, _, _ = self.capture(
            "casos",
            "editar",
            "--exercicio",
            "7",
            "--caso",
            "11",
            "--peso",
            "0",
        )
        self.assertEqual(code, 0)
        call = self.last_call("PATCH", "/api/v1/exercises/7/teaching/cases/11")
        self.assertEqual(call["json"], {"weight": 0})

        code, _, stderr = self.capture(
            "casos",
            "editar",
            "--exercicio",
            "7",
            "--caso",
            "11",
            "--peso",
            "101",
        )
        self.assertEqual(code, 2)
        self.assertIn("--peso", stderr)


if __name__ == "__main__":
    unittest.main()
