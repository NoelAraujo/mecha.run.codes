"""Streamable HTTP transport for the run.codes MCP server (JSON-RPC 2.0 over POST /mcp)."""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TextIO
from uuid import uuid4

from .client import DEFAULT_TIMEOUT, ApiClient
from .mcp import PROTOCOL_VERSIONS, McpServer

MAX_HTTP_BODY_BYTES = 10_000_000


def create_http_server(
    *,
    base_url: str,
    session: str = "",
    token: str = "",
    host: str = "127.0.0.1",
    port: int = 8765,
    timeout: float = DEFAULT_TIMEOUT,
    stderr: TextIO | None = None,
) -> ThreadingHTTPServer:
    """Build a ThreadingHTTPServer exposing the MCP Streamable HTTP endpoint at ``/mcp``."""
    err_stream = stderr if stderr is not None else sys.stderr

    class McpHttpHandler(BaseHTTPRequestHandler):
        def _send_json(
            self,
            status_code: int,
            payload: dict[str, object] | None,
            *,
            session_id: str | None = None,
        ) -> None:
            body = (
                json.dumps(payload, ensure_ascii=False).encode("utf-8")
                if payload is not None
                else b""
            )
            self.send_response(status_code)
            self.send_header("MCP-Protocol-Version", PROTOCOL_VERSIONS[0])
            if session_id:
                self.send_header("Mcp-Session-Id", session_id)
            if body:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _client_for_request(self) -> ApiClient:
            auth = self.headers.get("Authorization", "").strip()
            if auth.lower().startswith("bearer "):
                caller_token = auth.split(None, 1)[1].strip()
                return ApiClient(base_url, "", timeout=timeout, token=caller_token)
            return ApiClient(base_url, session, timeout=timeout, token=token)

        def do_POST(self) -> None:
            if self.path.split("?", 1)[0] != "/mcp":
                self._send_json(404, {"error": "Endpoint MCP disponível em POST /mcp."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "Content-Length inválido."})
                return
            if length <= 0 or length > MAX_HTTP_BODY_BYTES:
                self._send_json(413, {"error": "Tamanho da requisição fora do limite."})
                return
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            session_id = self.headers.get("Mcp-Session-Id") or str(uuid4())
            mcp = McpServer(self._client_for_request(), stderr=err_stream)
            response = mcp.handle_line(raw)
            if response is None:
                self._send_json(202, None, session_id=session_id)
                return
            self._send_json(200, response, session_id=session_id)

        def do_DELETE(self) -> None:
            if self.path.split("?", 1)[0] != "/mcp":
                self._send_json(404, {"error": "Não encontrado."})
                return
            self._send_json(204, None)

        def do_GET(self) -> None:
            if self.path.split("?", 1)[0] == "/health":
                self._send_json(200, {"status": "ok", "transport": "streamable-http"})
                return
            self._send_json(405, {"error": "Use POST /mcp para enviar mensagens JSON-RPC."})

        def log_message(self, format: str, *args: object) -> None:
            return

    return ThreadingHTTPServer((host, port), McpHttpHandler)


def serve_http(
    *,
    base_url: str,
    session: str = "",
    token: str = "",
    host: str = "127.0.0.1",
    port: int = 8765,
    timeout: float = DEFAULT_TIMEOUT,
) -> int:
    server = create_http_server(
        base_url=base_url,
        session=session,
        token=token,
        host=host,
        port=port,
        timeout=timeout,
    )
    print(
        f"Servidor MCP Streamable HTTP ouvindo em http://{host}:{port}/mcp",
        file=sys.stderr,
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
