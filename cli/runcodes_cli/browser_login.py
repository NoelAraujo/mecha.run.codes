"""Browser-based Authorization Code + PKCE (S256) login for the CLI."""

from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

from .client import ApiClient, ApiError

DEFAULT_BROWSER_SCOPES = ("read", "drafts:write", "validate")


def generate_pkce_pair() -> tuple[str, str]:
    """Return ``(code_verifier, code_challenge_s256)``."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_authorize_url(
    base_url: str,
    *,
    challenge: str,
    redirect_uri: str,
    state: str,
    label: str = "runcodes CLI",
    scopes: tuple[str, ...] = DEFAULT_BROWSER_SCOPES,
) -> str:
    query = urlencode(
        {
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "redirect_uri": redirect_uri,
            "state": state,
            "label": label,
            "scopes": ",".join(scopes),
        }
    )
    return f"{base_url.rstrip('/')}/#/autorizar-cli?{query}"


def run_browser_pkce_login(
    base_url: str,
    *,
    label: str = "runcodes CLI",
    scopes: tuple[str, ...] = DEFAULT_BROWSER_SCOPES,
    timeout: float = 180.0,
    open_browser: bool = True,
    on_url: Any = None,
) -> dict[str, Any]:
    """Run local loopback PKCE callback, exchange code for Bearer token, return payload."""
    verifier, challenge = generate_pkce_pair()
    state = secrets.token_urlsafe(24)
    received: dict[str, str] = {}
    done = threading.Event()

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            params = parse_qs(parsed.query)
            code = (params.get("code") or [""])[0]
            returned_state = (params.get("state") or [""])[0]
            if not code or returned_state != state:
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(
                    b"<h1>Autorizacao invalida</h1><p>Volte ao terminal e tente novamente.</p>"
                )
                return
            received["code"] = code
            done.set()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                b"<h1>CLI autorizada</h1><p>Voce ja pode fechar esta aba e voltar ao terminal.</p>"
            )

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), CallbackHandler)
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}/callback"
    auth_url = build_authorize_url(
        base_url,
        challenge=challenge,
        redirect_uri=redirect_uri,
        state=state,
        label=label,
        scopes=scopes,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        if callable(on_url):
            on_url(auth_url)
        if open_browser:
            webbrowser.open(auth_url)
        if not done.wait(timeout=timeout):
            raise ApiError(
                0,
                "Tempo esgotado aguardando a autorização no navegador.",
            )
    finally:
        server.shutdown()
        server.server_close()

    client = ApiClient(base_url, "", timeout=30.0)
    payload = client.post(
        "/auth/cli/token",
        data={
            "code": received["code"],
            "code_verifier": verifier,
            "redirect_uri": redirect_uri,
        },
    )
    if not isinstance(payload, dict) or not payload.get("token"):
        raise ApiError(500, "A API não devolveu um token pessoal na troca PKCE.")
    return payload
