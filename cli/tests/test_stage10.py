"""Etapa 10 CLI e MCP: Bearer token, PKCE browser login, planos de publicação e MCP HTTP."""

import contextlib
import io
import json
import threading
import unittest
import urllib.request

from runcodes_cli.browser_login import build_authorize_url, generate_pkce_pair
from runcodes_cli.client import ApiClient
from runcodes_cli.main import main
from runcodes_cli.mcp import call_tool
from runcodes_cli.mcp_http import create_http_server
from tests.support import FakeApi


class Stage10CliAndMcpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = FakeApi().start()

    @classmethod
    def tearDownClass(cls):
        cls.api.stop()

    def setUp(self):
        self.api.requests.clear()
        self.api.calls.clear()

    def test_pkce_pair_and_authorize_url(self):
        verifier, challenge = generate_pkce_pair()
        self.assertGreaterEqual(len(verifier), 43)
        self.assertNotIn("=", challenge)
        url = build_authorize_url(
            "http://127.0.0.1:18090",
            challenge=challenge,
            redirect_uri="http://127.0.0.1:45555/callback",
            state="st1",
            label="CLI",
            scopes=("read", "drafts:write"),
        )
        self.assertIn("#/autorizar-cli?", url)
        self.assertIn("code_challenge=", url)
        self.assertIn("state=st1", url)

    def test_bearer_token_skips_csrf_and_works_in_cli_and_mcp(self):
        client = ApiClient(self.api.url, token="rc_my_personal_token")
        self.assertTrue(client.has_auth)
        result = call_tool(client, "preparar_publicacao", {"lista": 1})
        self.assertFalse(result["isError"])
        payload = json.loads(result["content"][0]["text"])
        self.assertIn("#/planos/", payload["approval_url"])
        # Bearer requests must not trigger GET /api/v1/session/csrf
        self.assertNotIn("/api/v1/session/csrf", self.api.requests)

    def test_cli_tokens_progresso_and_publish_plan_commands(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["--url", self.api.url, "--token", "rc_tok", "tokens", "listar", "--json"])
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(json.loads(stdout.getvalue())[0]["prefix"], "rc_123456789")

        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["--url", self.api.url, "--token", "rc_tok", "progresso", "meu", "--turma", "3", "--json"])
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(json.loads(stdout.getvalue())["scope"], "self")

        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["--url", self.api.url, "--token", "rc_tok", "listas", "preparar-publicacao", "--id", "1", "--json"])
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertIn("#/planos/", json.loads(stdout.getvalue())["approval_url"])

        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["--url", self.api.url, "--token", "rc_tok", "turmas", "rotacionar-codigo", "--id", "3", "--json"])
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(json.loads(stdout.getvalue())["enrollment_code"], "NEWCODE9")

    def test_mcp_streamable_http_handles_initialize_and_tools_call(self):
        server = create_http_server(
            base_url=self.api.url,
            session="",
            token="rc_default",
            host="127.0.0.1",
            port=0,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("Mcp-Session-Id", resp.headers)
                data = json.loads(resp.read().decode())
                self.assertEqual(data["id"], 1)

            req2 = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "rotacionar_codigo_turma", "arguments": {"turma": 3}},
                    }
                ).encode(),
                headers={"Content-Type": "application/json", "Authorization": "Bearer rc_caller"},
                method="POST",
            )
            with urllib.request.urlopen(req2, timeout=5) as resp2:
                self.assertEqual(resp2.status, 200)
                data2 = json.loads(resp2.read().decode())
                self.assertFalse(data2["result"]["isError"])
                body = json.loads(data2["result"]["content"][0]["text"])
                self.assertEqual(body["enrollment_code"], "NEWCODE9")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
