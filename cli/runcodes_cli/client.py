"""Standard-library HTTP client shared by the CLI and the local MCP server.

The client speaks the same ``/api/v1`` routes as the web UI.  It carries only
the browser cookie (``RUNCODES_SESSION`` or the file saved by ``runcodes
login``) and asks the backend to authorize every call; it never decides
permissions locally.

Mutating methods obtain the Django CSRF token from the ``csrftoken`` cookie
when present and otherwise from ``GET /api/v1/session/csrf``.  The token is
sent in ``X-CSRFToken`` as the session authentication requires.  Uploads use
``multipart/form-data`` built in-process and downloads keep the filename from
``Content-Disposition``.
"""

import json
import mimetypes
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from email.message import Message
from pathlib import Path
from typing import Any
from uuid import uuid4

API_PREFIX = "/api/v1"
SESSION_COOKIE = "sessionid"
CSRF_COOKIE = "csrftoken"
CSRF_HEADER = "X-CSRFToken"
MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_TIMEOUT = 30.0
USER_AGENT = "runcodes-cli/0.2 (+https://run.codes)"


class ApiError(RuntimeError):
    """An HTTP, network or protocol failure with the server's detail."""

    def __init__(
        self,
        status: int,
        message: str,
        payload: Any = None,
    ):
        super().__init__(message)
        self.status = status
        self.payload = payload


@dataclass
class ApiResponse:
    status: int
    body: bytes
    content_type: str
    headers: Message


@dataclass
class Downloaded:
    """Result of a binary download, with or without writing it to disk."""

    path: str | None
    filename: str | None
    data: bytes
    size: int


def _stringify_detail(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return "; ".join(_stringify_detail(item) for item in value)
    if isinstance(value, dict):
        return "; ".join(
            f"{key}: {_stringify_detail(item)}" for key, item in value.items()
        )
    return json.dumps(value, ensure_ascii=False)


def error_message(payload: Any, body: bytes | None = None) -> str:
    """Human message from a DRF ``detail`` or field-error payload."""
    if isinstance(payload, dict):
        detail = payload.get("detail")
        if detail not in (None, ""):
            return _stringify_detail(detail)
        parts = [
            f"{key}: {_stringify_detail(value)}"
            for key, value in payload.items()
            if key != "deliveries"
        ]
        if parts:
            return "; ".join(parts)
    if body:
        text = body.decode("utf-8", errors="replace").strip()
        if text:
            return text[:2000]
    return "sem detalhe"


def parse_json(body: bytes) -> Any:
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def filename_from_disposition(value: str | None) -> str | None:
    """Extracts the filename from a ``Content-Disposition`` header."""
    if not value:
        return None
    for part in value.split(";"):
        part = part.strip()
        if part.lower().startswith("filename*="):
            raw = part.split("=", 1)[1].strip()
            charset, separator, encoded = raw.partition("''")
            if separator:
                try:
                    name = urllib.parse.unquote(
                        encoded, encoding=charset or "utf-8", errors="replace"
                    )
                except LookupError:
                    name = urllib.parse.unquote(encoded)
                return _safe_filename(name)
            return _safe_filename(urllib.parse.unquote(raw.strip('"')))
    for part in value.split(";"):
        part = part.strip()
        if part.lower().startswith("filename="):
            raw = part.split("=", 1)[1].strip()
            return _safe_filename(raw.strip('"'))
    return None


def _safe_filename(name: str) -> str:
    name = Path(name.replace("\\", "/")).name.strip()
    return name or "download"


def _field_bytes(value: Any) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, bool):
        return b"true" if value else b"false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False).encode("utf-8")
    return str(value).encode("utf-8")


def _file_parts(value: Any) -> tuple[str, bytes, str]:
    """Accepts a path, raw bytes or ``(filename, content[, content_type])``."""
    if isinstance(value, tuple):
        if len(value) == 2:
            filename, content = value
            content_type = None
        elif len(value) == 3:
            filename, content, content_type = value
        else:
            raise TypeError("Arquivo deve ser (nome, conteúdo) ou (nome, conteúdo, tipo).")
        if isinstance(content, str):
            content = content.encode("utf-8")
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError("O conteúdo do arquivo deve ser bytes.")
        filename = _safe_filename(str(filename))
        return (
            filename,
            bytes(content),
            content_type or _guess_type(filename),
        )
    if isinstance(value, (bytes, bytearray)):
        return "file", bytes(value), "application/octet-stream"
    if isinstance(value, (str, os.PathLike)):
        path = Path(value).expanduser()
        content = path.read_bytes()
        return path.name, content, _guess_type(path.name)
    raise ValueError("Arquivo deve ser um caminho, bytes ou uma tupla (nome, conteúdo).")


def _guess_type(filename: str) -> str:
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or "application/octet-stream"


def _encode_multipart(
    fields: dict[str, Any], files: dict[str, Any]
) -> tuple[str, bytes]:
    boundary = "----runcodes" + uuid4().hex
    chunks: list[bytes] = []
    for name, value in fields.items():
        if value is None:
            continue
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        chunks.append(
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        )
        chunks.append(_field_bytes(value))
        chunks.append(b"\r\n")
    for name, value in files.items():
        filename, content, content_type = _file_parts(value)
        filename = filename.replace('"', "%22").replace("\r", "").replace("\n", "")
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        chunks.append(
            (
                f'Content-Disposition: form-data; name="{name}"; '
                f'filename="{filename}"\r\n'
            ).encode()
        )
        chunks.append(f"Content-Type: {content_type}\r\n\r\n".encode("ascii"))
        chunks.append(content)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("ascii"))
    return boundary, b"".join(chunks)


def _query_string(params: dict[str, Any] | None) -> str:
    if not params:
        return ""
    pairs: list[tuple[str, str]] = []
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, (list, tuple)):
            pairs.extend((key, str(item)) for item in value if item is not None)
        elif isinstance(value, bool):
            pairs.append((key, "true" if value else "false"))
        else:
            pairs.append((key, str(value)))
    return urllib.parse.urlencode(pairs, doseq=True)


@dataclass
class ApiClient:
    base_url: str
    session: str = ""
    timeout: float = DEFAULT_TIMEOUT
    token: str = ""
    _cookies: dict[str, str] = field(default_factory=dict, init=False, repr=False)
    _csrf_token: str | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/")
        try:
            self.timeout = float(self.timeout)
        except (TypeError, ValueError):
            self.timeout = DEFAULT_TIMEOUT
        raw_session = (self.session or "").strip()
        if not self.token:
            if raw_session.lower().startswith("bearer "):
                self.token = raw_session.split(None, 1)[1].strip()
                self.session = ""
            elif raw_session.startswith("rc_") and "=" not in raw_session:
                self.token = raw_session
                self.session = ""
        self.token = (self.token or "").strip()
        self._parse_session()

    @property
    def has_auth(self) -> bool:
        return bool(self.token or self.session)

    # ------------------------------------------------------------------ setup

    @classmethod
    def from_env(cls) -> "ApiClient":
        base = os.environ.get("RUNCODES_API_URL", "http://127.0.0.1:18090")
        session = os.environ.get("RUNCODES_SESSION", "")
        token = os.environ.get("RUNCODES_TOKEN", "")
        timeout: float = DEFAULT_TIMEOUT
        raw_timeout = os.environ.get("RUNCODES_TIMEOUT", "").strip()
        if raw_timeout:
            try:
                timeout = float(raw_timeout)
            except ValueError:
                timeout = DEFAULT_TIMEOUT
        return cls(base.rstrip("/"), session, timeout, token=token)

    def _parse_session(self) -> None:
        self._cookies = {}
        for part in self.session.replace("\n", ";").split(";"):
            part = part.strip()
            if not part:
                continue
            name, separator, value = part.partition("=")
            if not separator:
                continue
            name = name.strip()
            if name:
                self._cookies[name] = value.strip()
        if CSRF_COOKIE in self._cookies:
            self._csrf_token = self._cookies[CSRF_COOKIE]

    # ---------------------------------------------------------------- cookies

    @property
    def cookies(self) -> dict[str, str]:
        return dict(self._cookies)

    def cookie_header(self) -> str:
        return "; ".join(f"{name}={value}" for name, value in self._cookies.items())

    def session_cookie(self) -> str:
        """Only the cookies the CLI persists: session and CSRF."""
        return "; ".join(
            f"{name}={self._cookies[name]}"
            for name in (SESSION_COOKIE, CSRF_COOKIE)
            if name in self._cookies
        )

    def _capture_cookies(self, headers: Message | None) -> None:
        if headers is None:
            return
        values = headers.get_all("Set-Cookie") or []
        for value in values:
            pair = value.split(";", 1)[0].strip()
            name, separator, raw = pair.partition("=")
            name = name.strip()
            if not separator or name not in (SESSION_COOKIE, CSRF_COOKIE):
                continue
            self._cookies[name] = raw.strip()
        if CSRF_COOKIE in self._cookies:
            self._csrf_token = self._cookies[CSRF_COOKIE]

    # -------------------------------------------------------------------- CSRF

    def csrf_token(self) -> str:
        """Returns a usable CSRF token, fetching one only when necessary."""
        if self._csrf_token:
            return self._csrf_token
        if CSRF_COOKIE in self._cookies:
            self._csrf_token = self._cookies[CSRF_COOKIE]
            return self._csrf_token
        try:
            payload = self.request("GET", "/session/csrf")
        except ApiError as error:
            raise ApiError(
                error.status,
                "Não foi possível obter o token CSRF em /api/v1/session/csrf; "
                f"a requisição de escrita não foi enviada. Detalhe: {error}",
                payload=error.payload,
            ) from error
        token = payload.get("csrf_token") if isinstance(payload, dict) else None
        if not token:
            raise ApiError(
                400,
                "A API não devolveu csrf_token em /api/v1/session/csrf; "
                "a requisição de escrita não foi enviada.",
            )
        self._csrf_token = str(token)
        self._cookies.setdefault(CSRF_COOKIE, self._csrf_token)
        return self._csrf_token

    # ------------------------------------------------------------------ calls

    def _url(self, path: str) -> str:
        path = str(path).strip()
        if path.startswith(("http://", "https://")):
            return path
        if not path.startswith("/"):
            path = "/" + path
        if path == API_PREFIX or path.startswith(API_PREFIX + "/"):
            return self.base_url + path
        return self.base_url + API_PREFIX + path

    def _build_body(
        self,
        data: Any,
        files: dict[str, Any] | None,
    ) -> tuple[bytes | None, str | None]:
        if files:
            fields = data if isinstance(data, dict) else {}
            boundary, body = _encode_multipart(fields, files)
            return body, f"multipart/form-data; boundary={boundary}"
        if data is None:
            return None, None
        if isinstance(data, (bytes, bytearray)):
            return bytes(data), "application/octet-stream"
        return (
            json.dumps(data, ensure_ascii=False).encode("utf-8"),
            "application/json",
        )

    def _send(
        self,
        method: str,
        path: str,
        *,
        data: Any = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        accept: str | None = None,
    ) -> ApiResponse:
        method = method.upper()
        query = _query_string(params)
        url = self._url(path) + (f"?{query}" if query else "")
        body, content_type = self._build_body(data, files)
        headers = {
            "Accept": accept or "application/json, */*",
            "User-Agent": USER_AGENT,
        }
        # Bearer tokens are stateless and CSRF-exempt; session cookies need CSRF.
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        else:
            if method in MUTATING_METHODS:
                headers[CSRF_HEADER] = self.csrf_token()
            cookie = self.cookie_header()
            if cookie:
                headers["Cookie"] = cookie
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(
            url, data=body, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                self._capture_cookies(response.headers)
                payload = response.read()
                response_headers = response.headers
                status = response.status
        except urllib.error.HTTPError as error:
            raw = error.read()
            self._capture_cookies(error.headers)
            parsed = parse_json(raw)
            raise ApiError(
                error.code,
                error_message(parsed, raw),
                payload=parsed,
            ) from error
        except TimeoutError as error:
            raise ApiError(
                0,
                f"Tempo esgotado ao acessar a API em {self.base_url}.",
            ) from error
        except urllib.error.URLError as error:
            reason = getattr(error, "reason", error)
            raise ApiError(
                0, f"Não foi possível acessar a API em {self.base_url}: {reason}"
            ) from error
        except OSError as error:
            raise ApiError(
                0, f"Falha de rede ao acessar a API em {self.base_url}: {error}"
            ) from error
        return ApiResponse(
            status=status,
            body=payload,
            content_type=response_headers.get("Content-Type", ""),
            headers=response_headers,
        )

    def request_response(
        self,
        method: str,
        path: str,
        *,
        data: Any = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        accept: str | None = None,
    ) -> ApiResponse:
        """Like :meth:`request` but returns the raw response body."""
        return self._send(
            method, path, data=data, files=files, params=params, accept=accept
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        data: Any = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        accept: str | None = None,
    ) -> Any:
        response = self._send(
            method, path, data=data, files=files, params=params, accept=accept
        )
        if not response.body:
            return None
        content_type = (response.content_type or "").lower()
        if "json" in content_type:
            parsed = parse_json(response.body)
            if parsed is not None:
                return parsed
        return response.body

    # -------------------------------------------------------------- shortcuts

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", path, params=params)

    def post(
        self,
        path: str,
        data: Any = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return self.request("POST", path, data=data, files=files, params=params)

    def put(
        self,
        path: str,
        data: Any = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return self.request("PUT", path, data=data, files=files, params=params)

    def patch(
        self,
        path: str,
        data: Any = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return self.request("PATCH", path, data=data, files=files, params=params)

    def delete(
        self,
        path: str,
        data: Any = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return self.request("DELETE", path, data=data, params=params)

    # ---------------------------------------------------------------- download

    def download(
        self,
        path: str,
        out: str | os.PathLike[str] | None = None,
        *,
        method: str = "GET",
        params: dict[str, Any] | None = None,
        data: Any = None,
        files: dict[str, Any] | None = None,
    ) -> Downloaded:
        """Downloads a binary response, keeping the server-provided name.

        With ``out`` pointing to a directory (or ending in a separator) the
        body is written inside it using ``Content-Disposition``.  With ``out``
        as a file path that exact path is used.
        """
        response = self._send(
            method, path, params=params, data=data, files=files, accept="*/*"
        )
        filename = filename_from_disposition(
            response.headers.get("Content-Disposition")
        )
        if out is None:
            return Downloaded(
                path=None,
                filename=filename,
                data=response.body,
                size=len(response.body),
            )
        raw_out = str(out)
        target = Path(raw_out).expanduser()
        is_directory = raw_out.endswith((os.sep, "/")) or (
            target.exists() and target.is_dir()
        )
        if is_directory:
            target = target / (filename or "download")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(response.body)
        except OSError as error:
            raise ApiError(
                0, f"Não foi possível gravar {target}: {error}"
            ) from error
        return Downloaded(
            path=str(target),
            filename=filename or target.name,
            data=response.body,
            size=len(response.body),
        )

    # ------------------------------------------------------------- auth flows

    def login(self, email: str, password: str) -> dict[str, Any]:
        """Signs in and keeps only the cookies; the password is not stored."""
        payload = self.post("/session/login", data={"email": email, "password": password})
        if SESSION_COOKIE not in self._cookies:
            raise ApiError(
                400,
                "A API aceitou o login mas não devolveu o cookie de sessão "
                "(sessionid). Nada foi salvo.",
            )
        if isinstance(payload, dict) and payload.get("csrf_token"):
            self._csrf_token = str(payload["csrf_token"])
            self._cookies.setdefault(CSRF_COOKIE, self._csrf_token)
        self.session = self.session_cookie()
        return {"email": email, "session": self.session}

    def logout(self) -> None:
        """Calls the logout route and forgets the local cookies."""
        try:
            self.post("/session/logout")
        finally:
            self.session = ""
            self._cookies = {}
            self._csrf_token = None
