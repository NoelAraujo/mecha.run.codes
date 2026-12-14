"""Fake ``/api/v1`` server shared by the CLI and MCP tests.

The fake models the real contract that matters for the clients:

- the session cookie is required for every route except ``/session/csrf`` and
  ``/session/login``;
- every unsafe method requires ``X-CSRFToken`` equal to the ``csrftoken``
  cookie, as Django's session authentication does;
- ``/session/csrf`` sets the cookie and returns the token, and
  ``/session/login`` sets ``sessionid`` on success;
- binary routes answer with ``Content-Disposition`` filenames.

Every request is recorded in ``FakeApi.calls`` (method, path, cookie, CSRF
header and raw body) so the tests can assert what the client sent.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar
from urllib.parse import parse_qs, urlsplit

CSRF_TOKEN = "test-csrf-token"
EMAIL = "professor@example.invalid"
PASSWORD = "segredo-de-teste"
SESSION_VALUE = "ok"

PROFILE = {"email": "a@example.invalid", "is_admin": False, "can_create_offerings": True}
OFFERINGS = [{"id": 3, "classroom": "Programação", "year": 2026, "term": 2}]
OFFERING_SETTINGS = {
    "id": 3,
    "course": 11,
    "year": 2026,
    "term": 2,
    "classroom": "Programação",
    "end_date": "2026-12-20",
    "visible_to_enroll": True,
    "enrollment_code": "ABC123",
    "can_edit": True,
    "can_view_enrollments": True,
    "can_delete": True,
    "delete_confirmation": "T3",
    "deliveries": 0,
}
ENROLLMENTS = [
    {"email": "a@example.invalid", "role": 0, "banned": False},
    {"email": "prof@example.invalid", "role": 2, "banned": False},
]
OUTBOX = {
    "smtp_configured": False,
    "delivery_backend": None,
    "items": [
        {
            "id": 1,
            "requested_by": "prof@example.invalid",
            "subject": "[mecha.run.codes - Programação] Aviso",
            "message": "Olá",
            "recipients": ["a@example.invalid"],
            "status": "pending",
            "delivery_backend": "",
            "error": "",
            "created_at": "2026-11-25T12:00:00Z",
            "sent_at": None,
        }
    ],
}
EXERCISES = [
    {
        "id": 7,
        "offering_id": 3,
        "title": "Soma",
        "description": "Some dois inteiros.",
        "open_date": "2026-11-01T12:00:00Z",
        "deadline": "2026-12-01T12:00:00Z",
    }
]
ARCHIVED = [
    {
        "id": 8,
        "offering_id": 3,
        "title": "Antiga",
        "description": "",
        "open_date": "2026-01-01T12:00:00Z",
        "deadline": "2026-02-01T12:00:00Z",
    }
]
SOURCES = [
    {
        "id": 9,
        "offering_id": 3,
        "title": "Fonte",
        "description": "",
        "open_date": "2026-01-01T12:00:00Z",
        "deadline": "2026-02-01T12:00:00Z",
    }
]
FORMATS = [
    {"id": 1, "name": "C", "extension": "c"},
    {"id": 3, "name": "Python", "extension": "py"},
]
HISTORY = [
    {
        "id": 9,
        "status": 5,
        "score": "10.00",
        "commit_time": "2026-11-25T12:00:00Z",
    }
]
RESULTS = [
    {
        "id": 9,
        "user_email_id": "a@example.invalid",
        "status": 5,
        "score": "10.00",
        "commit_time": "2026-11-25T12:00:00Z",
    }
]
EXERCISE_DETAIL = {
    "id": 7,
    "offering_id": 3,
    "title": "Soma",
    "description": "Some dois inteiros.",
    "open_date": "2026-11-01T12:00:00Z",
    "deadline": "2026-12-01T12:00:00Z",
    "can_view_results": True,
    "can_edit": True,
    "type": 0,
    "markdown": True,
}
EXERCISE_CONFIG = {
    "id": 7,
    "title": "Soma",
    "description": "Some dois inteiros.",
    "type": 0,
    "open_date": "2026-11-01T12:00:00Z",
    "deadline": "2026-12-01T12:00:00Z",
    "show_before_opening": False,
    "markdown": True,
    "public": False,
    "allowed_files": [1, 3],
}
CASES = [
    {
        "id": 11,
        "input_type": 1,
        "output_type": 1,
        "abs_error": None,
        "cputime": 3,
        "maxmemsize": 128,
        "stacksize": 16,
        "file_size": 1024,
        "show_input": False,
        "show_expected_output": False,
        "show_user_output": False,
    }
]
CASE_DETAIL = {
    **CASES[0],
    "input": "1 2",
    "output": "3",
    "input_base64": None,
    "output_base64": None,
}
AUXILIARY = [{"id": 5, "path": "anexo.txt"}]
JOBS = [
    {
        "id": 3,
        "kind": "regrade",
        "status": "queued",
        "total": 1,
        "processed": 0,
        "skipped": 0,
        "item_errors": [],
        "error": "",
        "created_at": "2026-11-25T12:00:00Z",
        "finished_at": None,
        "download_url": None,
        "retryable": False,
    }
]
REFERENCE_RUN = {
    "id": 1,
    "status": "queued",
    "filename": "referencia.py",
    "language": "py",
    "entry_point": "",
    "total_cases": 2,
    "checked_cases": 2,
    "correct_cases": 0,
    "score": None,
    "expected_score": "10.00",
    "issues": [],
    "results": [],
    "error": "",
    "cancel_requested": False,
    "can_cancel": True,
    "created_at": "2026-11-25T12:00:00Z",
    "started_at": None,
    "finished_at": None,
}
SUBMISSION_DETAIL = {
    "id": 9,
    "exercise_id": 7,
    "status": 5,
    "score": "10.00",
    "corrects": 4,
    "commit_time": "2026-11-25T12:00:00Z",
    "diagnostic": None,
    "execution": {
        "executor": "docker",
        "runtime": "python3.13",
        "created_at": "2026-11-25T12:01:00Z",
    },
}
SUBMISSION_CASES = [
    {
        "exercise_case_id": 11,
        "status": 4,
        "cputime": 0.1,
        "memused": 1024,
        "diagnostic": None,
    }
]
COMMENTS = [
    {
        "id": 1,
        "author_email": "prof@example.invalid",
        "text": "Bom trabalho",
        "created_at": "2026-11-25T12:02:00Z",
    }
]
LISTS = [
    {
        "id": 1,
        "offering_id": 3,
        "title": "Lista 1",
        "description": "",
        "open_date": "2026-11-01T12:00:00Z",
        "deadline": "2026-12-01T12:00:00Z",
        "state": "draft",
        "revision": 1,
        "published_at": None,
        "items": [
            {"exercise_id": 7, "title": "Soma", "position": 1, "archived": False}
        ],
        "item_count": 1,
    }
]
LIST_DETAIL = LISTS[0]
LIBRARY = [
    {
        "id": 8,
        "title": "Público",
        "description": "Da biblioteca",
        "markdown": True,
        "source_offering": {
            "id": 3,
            "course_id": 11,
            "course": "Programação",
            "year": 2026,
            "term": 2,
            "classroom": "Programação",
        },
        "formats": FORMATS,
        "case_count": 2,
        "can_copy": True,
    }
]
LIBRARY_OFFERINGS = [
    {
        "id": 3,
        "course_id": 11,
        "course": "Programação",
        "year": 2026,
        "term": 2,
        "classroom": "Programação",
    }
]
PROGRESS = {
    "scope": {
        "offering": {"id": 3, "year": 2026, "term": 2, "classroom": "Programação"},
        "exercise": None,
        "start": "2026-09-01",
        "end": "2026-11-30",
        "bucket": "day",
    },
    "totals": {
        "submissions": 12,
        "students": 5,
        "graded": 10,
        "pending": 2,
        "completed_students": 4,
        "enrolled_students": 10,
        "completion_rate": 0.4,
        "mean": 7.25,
        "median": 7.5,
        "min": 0.0,
        "max": 10.0,
    },
    "by_exercise": [
        {
            "id": 7,
            "title": "Soma",
            "offering_id": 3,
            "submissions": 12,
            "students": 5,
            "graded": 10,
            "completed_students": 4,
            "completion_rate": 0.4,
            "mean": 7.25,
            "median": 7.5,
        }
    ],
}


class ApiHandler(BaseHTTPRequestHandler):
    get_routes: ClassVar[dict[str, Any]] = {
        "/api/v1/teaching/profile": PROFILE,
        "/api/v1/offerings": OFFERINGS,
        "/api/v1/teaching/offerings/3": OFFERING_SETTINGS,
        "/api/v1/offerings/3/enrollments": ENROLLMENTS,
        "/api/v1/offerings/3/teaching/mail": OUTBOX,
        "/api/v1/offerings/3/exercises": EXERCISES,
        "/api/v1/offerings/3/teaching/archived": ARCHIVED,
        "/api/v1/offerings/3/teaching/sources": SOURCES,
        "/api/v1/offerings/3/teaching/formats": FORMATS,
        "/api/v1/exercises/7": EXERCISE_DETAIL,
        "/api/v1/exercises/7/teaching/config": EXERCISE_CONFIG,
        "/api/v1/exercises/7/teaching/cases": CASES,
        "/api/v1/exercises/7/teaching/cases/11": CASE_DETAIL,
        "/api/v1/exercises/7/teaching/auxiliary": AUXILIARY,
        "/api/v1/exercises/7/teaching/jobs": JOBS,
        "/api/v1/exercises/7/teaching/reference-runs": [REFERENCE_RUN],
        "/api/v1/exercises/7/history": HISTORY,
        "/api/v1/exercises/7/teaching/results": RESULTS,
        "/api/v1/submissions/9": SUBMISSION_DETAIL,
        "/api/v1/submissions/9/cases": SUBMISSION_CASES,
        "/api/v1/submissions/9/comments": COMMENTS,
        "/api/v1/submissions/9/teaching/prompt-review": {"alerts": [], "partial": False},
        "/api/v1/offerings/3/exercise-lists": LISTS,
        "/api/v1/exercise-lists/1": LIST_DETAIL,
        "/api/v1/library/exercises": LIBRARY,
        "/api/v1/library/offerings": LIBRARY_OFFERINGS,
        "/api/v1/library/formats": FORMATS,
        "/api/v1/offerings/3/teaching/statistics/history": PROGRESS,
        "/api/v1/auth/tokens": [
            {
                "id": 1,
                "name": "CLI",
                "prefix": "rc_123456789",
                "scopes": ["read", "drafts:write"],
                "active": True,
            }
        ],
        "/api/v1/offerings/3/progress": {
            "offering_id": 3,
            "scope": "self",
            "student_count": 1,
            "exercise_count": 1,
            "exercises": [
                {
                    "exercise_id": 7,
                    "title": "Soma",
                    "deadline": "2026-12-01T23:59:00Z",
                    "attempts": 2,
                    "best_score": 10.0,
                    "status": "concluido",
                }
            ],
        },
        "/api/v1/action-plans/11111111-2222-3333-4444-555555555555": {
            "id": "11111111-2222-3333-4444-555555555555",
            "kind": "publish_list",
            "offering_id": 3,
            "target_id": 1,
            "status": "pending",
            "approval_url": "http://127.0.0.1:18090/#/planos/11111111-2222-3333-4444-555555555555",
        },
    }

    binary_routes: ClassVar[dict[str, tuple[bytes, str, str]]] = {
        "/api/v1/exercises/7/teaching/results.csv": (
            b"submission,email,status,score\n9,a@example.invalid,5,10.00\n",
            "text/csv; charset=utf-8",
            "exercise-7.csv",
        ),
        "/api/v1/exercises/7/teaching/submissions.zip": (
            b"PK\x03\x04fake-zip",
            "application/zip",
            "exercise-7.zip",
        ),
        "/api/v1/exercises/7/teaching/auxiliary/5": (
            b"conteudo do anexo\n",
            "application/octet-stream",
            "anexo.txt",
        ),
        "/api/v1/offerings/3/teaching/results.csv": (
            b"email,name,identifier,Soma,average\na@example.invalid,Ana,,10.00,10.00\n",
            "text/csv; charset=utf-8",
            "offering-3-results.csv",
        ),
        "/api/v1/exercises/7/teaching/cases.zip": (
            b"PK\x05\x06" + b"\x00" * 18,
            "application/zip",
            "exercise-7-cases.zip",
        ),
    }

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def do_PUT(self):
        self.handle_request("PUT")

    def do_PATCH(self):
        self.handle_request("PATCH")

    def do_DELETE(self):
        self.handle_request("DELETE")

    # ------------------------------------------------------------- plumbing

    def read_body(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        return self.rfile.read(length) if length else b""

    def cookie_dict(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, separator, value = part.strip().partition("=")
            if separator and name:
                result[name.strip()] = value.strip()
        return result

    def json_body(self) -> Any:
        raw = self.body
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def csrf_ok(self) -> bool:
        cookies = self.cookie_dict()
        token = self.headers.get("X-CSRFToken")
        return bool(token) and cookies.get("csrftoken") == token

    def record(self, method: str) -> None:
        self.body = self.read_body()
        self.server.requests.append(self.path)
        self.server.calls.append(
            {
                "method": method,
                "path": self.path,
                "cookie": self.headers.get("Cookie") or "",
                "csrf": self.headers.get("X-CSRFToken") or "",
                "content_type": self.headers.get("Content-Type") or "",
                "body": self.body,
                "json": self.json_body(),
            }
        )

    def handle_request(self, method: str) -> None:
        parts = urlsplit(self.path)
        self.path_only = parts.path
        self.query = parse_qs(parts.query)
        self.record(method)
        self.server.last_method = method
        self.server.last_path = self.path

        if parts.path == "/api/v1/session/csrf" and method == "GET":
            self.handle_csrf()
            return
        if parts.path == "/api/v1/session/login" and method == "POST":
            self.handle_login()
            return
        if parts.path == "/api/v1/session/logout" and method == "POST":
            self.handle_logout()
            return

        if parts.path == "/api/v1/auth/cli/token" and method == "POST":
            self.reply(
                200,
                {
                    "token": "rc_pkce_token",
                    "token_id": 5,
                    "prefix": "rc_pkce_toke",
                    "email": EMAIL,
                    "scopes": ["read", "drafts:write"],
                    "expires_at": "2026-12-31T00:00:00Z",
                },
            )
            return

        auth_header = (self.headers.get("Authorization") or "").strip()
        bearer_ok = auth_header.lower().startswith("bearer rc_")
        if not bearer_ok:
            cookies = self.cookie_dict()
            session = cookies.get("sessionid")
            if session == "expired":
                self.reply(401, {"detail": "sessão expirada"})
                return
            if session != SESSION_VALUE:
                self.reply(403, {"detail": "sem sessão"})
                return
            if method in {"POST", "PUT", "PATCH", "DELETE"} and not self.csrf_ok():
                self.reply(403, {"detail": "CSRF token ausente ou inválido"})
                return
        # Offering 99 exists for the API but not for this account's teaching role.
        if parts.path.startswith("/api/v1/offerings/99/"):
            self.reply(403, {"detail": "não é professor da turma"})
            return
        if parts.path == "/api/v1/exercises/404":
            self.reply(404, {"detail": "não encontrado"})
            return
        if method == "GET":
            self.handle_get(parts)
        else:
            self.handle_mutation(method, parts)

    def handle_csrf(self) -> None:
        if not self.server.csrf_available:
            self.reply(403, {"detail": "csrf indisponível"})
            return
        self.reply(
            200,
            {"csrf_token": self.server.csrf_token, "google_enabled": False},
            headers={
                "Set-Cookie": (
                    f"csrftoken={self.server.csrf_token}; Path=/; SameSite=Lax"
                )
            },
        )

    def handle_login(self) -> None:
        if not self.csrf_ok():
            self.reply(403, {"detail": "CSRF token ausente ou inválido"})
            return
        payload = self.json_body() or {}
        if (
            payload.get("email") == self.server.email
            and payload.get("password") == self.server.password
        ):
            self.reply(
                200,
                {"csrf_token": self.server.csrf_token},
                headers={
                    "Set-Cookie": (
                        f"sessionid={SESSION_VALUE}; Path=/; SameSite=Lax"
                    )
                },
            )
        else:
            self.reply(401, {"detail": "Invalid credentials"})

    def handle_logout(self) -> None:
        if not self.csrf_ok():
            self.reply(403, {"detail": "CSRF token ausente ou inválido"})
            return
        if self.cookie_dict().get("sessionid") != SESSION_VALUE:
            self.reply(403, {"detail": "sem sessão"})
            return
        self.reply(204, None)

    def handle_get(self, parts) -> None:
        if parts.path in self.binary_routes:
            body, content_type, filename = self.binary_routes[parts.path]
            self.reply_bytes(200, body, content_type, filename)
            return
        if parts.path == "/api/v1/exercises/7/teaching/reference-runs/1":
            self.reply(200, self.reference_current())
            return
        payload = self.get_routes.get(parts.path)
        if payload is None:
            self.reply(404, {"detail": "não encontrado"})
            return
        query = self.query
        if query.get("exercise") not in (None, [], ["7"]):
            self.reply(400, {"detail": "exercício inválido"})
            return
        if parts.path.endswith("/teaching/statistics/history") and query.get("exercise"):
            payload = {
                **payload,
                "scope": {
                    **payload["scope"],
                    "exercise": {
                        "id": 7,
                        "title": "Soma",
                        "deadline": "2026-12-01",
                    },
                },
            }
        self.reply(200, payload)

    def handle_mutation(self, method: str, parts) -> None:
        body = self.json_body()
        path = parts.path
        if path == "/api/v1/teaching/offerings/3" and method == "PATCH":
            self.reply(200, {**OFFERING_SETTINGS, **(body or {})})
        elif path == "/api/v1/offerings/3/enrollments" and method == "POST":
            self.reply(
                200,
                {
                    "email": (body or {}).get("email"),
                    "role": (body or {}).get("role", 0),
                    "banned": (body or {}).get("banned", False),
                },
            )
        elif path == "/api/v1/offerings/3/teaching/mail" and method == "POST":
            self.reply(
                201,
                {
                    **OUTBOX["items"][0],
                    "id": 2,
                    "subject": (body or {}).get("subject"),
                    "message": (body or {}).get("message"),
                    "smtp_configured": False,
                    "delivery_backend": None,
                    "detail": "SMTP não configurado: registrado no outbox como pendente.",
                },
            )
        elif path == "/api/v1/offerings/3/exercises" and method == "POST":
            self.reply(201, {"id": 12, **(body or {})})
        elif path == "/api/v1/offerings/3/teaching/sources" and method == "POST":
            self.reply(201, {"id": 13, "offering_id": 3, **(body or {})})
        elif path == "/api/v1/exercises/7" and method == "PATCH":
            self.reply(200, {**EXERCISE_DETAIL, **(body or {})})
        elif path == "/api/v1/exercises/7/teaching/archive" and method == "POST":
            self.reply(200, {"archived": bool((body or {}).get("archived"))})
        elif path == "/api/v1/exercises/7/teaching/cases" and method == "POST":
            self.server.created_cases = body or {}
            self.reply(201, {"ids": [11]})
        elif path == "/api/v1/exercises/7/teaching/cases/11" and method == "PATCH":
            self.reply(200, {**CASE_DETAIL, **(body or {})})
        elif path == "/api/v1/exercises/7/teaching/cases/11" and method == "DELETE":
            self.reply(204, None)
        elif path == "/api/v1/exercises/7/teaching/cases/import" and method == "POST":
            self.reply(202, {**JOBS[0], "kind": "import", "id": 4})
        elif path == "/api/v1/submissions/9/teaching/requeue" and method == "POST":
            self.reply(202, {**SUBMISSION_DETAIL, "status": 0})
        elif path == "/api/v1/submissions/9/teaching/grade" and method == "PATCH":
            self.reply(
                200,
                {
                    **SUBMISSION_DETAIL,
                    "score": (body or {}).get("score"),
                    "status": 5,
                },
            )
        elif path == "/api/v1/submissions/9/comments" and method == "POST":
            self.reply(
                201,
                {
                    "id": 2,
                    "author_email": "prof@example.invalid",
                    "text": (body or {}).get("text"),
                    "created_at": "2026-11-25T12:03:00Z",
                },
            )
        elif path == "/api/v1/exercises/7/teaching/jobs" and method == "POST":
            self.reply(202, {**JOBS[0], "id": 3})
        elif path == "/api/v1/exercises/7/teaching/reference-preflight" and method == "POST":
            self.reply(
                200,
                {
                    "total_cases": 2,
                    "checked_cases": 2,
                    "issues": [],
                    "project": None,
                },
            )
        elif path == "/api/v1/exercises/7/teaching/reference-runs" and method == "POST":
            self.server.reference_started = True
            self.reply(202, {**REFERENCE_RUN, "id": 1})
        elif (
            path == "/api/v1/exercises/7/teaching/reference-runs/1/cancel"
            and method == "POST"
        ):
            self.reply(202, {**REFERENCE_RUN, "status": "cancelled"})
        elif path == "/api/v1/exercises/7/teaching/auxiliary" and method == "POST":
            self.reply(201, {"id": 5, "path": "anexo.txt"})
        elif path == "/api/v1/exercises/7/teaching/auxiliary/5" and method == "DELETE":
            self.reply(204, None)
        elif path == "/api/v1/offerings/3/exercise-lists" and method == "POST":
            self.reply(201, {**LIST_DETAIL, **(body or {}), "id": 2})
        elif path == "/api/v1/exercise-lists/1" and method == "PATCH":
            self.reply(200, {**LIST_DETAIL, **(body or {}), "revision": 2})
        elif path == "/api/v1/exercise-lists/1" and method == "DELETE":
            self.reply(204, None)
        elif path == "/api/v1/exercise-lists/1/items" and method in ("POST", "PUT"):
            self.reply(200, {**LIST_DETAIL, **(body or {}), "revision": 2})
        elif path == "/api/v1/exercise-lists/1/items/7" and method == "DELETE":
            self.reply(204, None)
        elif path == "/api/v1/exercise-lists/1/publish" and method == "POST":
            self.reply(
                200,
                {
                    **LIST_DETAIL,
                    "state": "published",
                    "revision": 2,
                    "published_at": "2026-11-25T12:00:00Z",
                },
            )
        elif path == "/api/v1/library/exercises/8/copy" and method == "POST":
            self.reply(201, {"id": 14, "offering_id": 3, **(body or {})})
        elif path == "/api/v1/auth/tokens" and method == "POST":
            self.reply(
                201,
                {
                    "id": 2,
                    "name": (body or {}).get("name", "CLI"),
                    "prefix": "rc_abcdef123",
                    "scopes": (body or {}).get("scopes", ["read"]),
                    "active": True,
                    "token": "rc_secret_token",
                },
            )
        elif path == "/api/v1/auth/tokens/1" and method == "DELETE":
            self.reply(204, None)
        elif path == "/api/v1/exercise-lists/1/publish-plans" and method == "POST":
            self.reply(
                201,
                {
                    "id": "11111111-2222-3333-4444-555555555555",
                    "kind": "publish_list",
                    "offering_id": 3,
                    "target_id": 1,
                    "status": "pending",
                    "expected_revision": 1,
                    "summary": {"title": "Lista 1", "item_count": 1},
                    "approval_url": "http://127.0.0.1:18090/#/planos/11111111-2222-3333-4444-555555555555",
                },
            )
        elif (
            path == "/api/v1/action-plans/11111111-2222-3333-4444-555555555555/approve"
            and method == "POST"
        ):
            self.reply(
                200,
                {
                    "plan": {
                        "id": "11111111-2222-3333-4444-555555555555",
                        "status": "executed",
                    },
                    "result": {**LIST_DETAIL, "state": "published"},
                },
            )
        elif (
            path == "/api/v1/offerings/3/teaching/enrollment-code/rotate"
            and method == "POST"
        ):
            self.reply(
                200,
                {"id": 3, "enrollment_code": "NEWCODE9", "visible_to_enroll": True},
            )
        elif path == "/api/v1/offerings/3/enrollments/bulk" and method == "POST":
            self.reply(
                200,
                {
                    "applied": [
                        {
                            "email": item["email"],
                            "action": item["action"],
                            "role": item.get("role", 0),
                            "banned": False,
                        }
                        for item in (body or {}).get("items", [])
                    ],
                    "errors": [],
                },
            )
        elif path == "/api/v1/exercises/7" and method == "DELETE":
            self.reply(204, None)
        else:
            self.reply(404, {"detail": "não encontrado"})

    # --------------------------------------------------------------- replies

    def reference_current(self) -> dict[str, Any]:
        statuses = self.server.reference_statuses or ("succeeded",)
        index = min(self.server.reference_polls, len(statuses) - 1)
        status = statuses[index]
        self.server.reference_polls += 1
        return {
            **REFERENCE_RUN,
            "status": status,
            "correct_cases": 2 if status == "succeeded" else 0,
            "score": "10.00" if status == "succeeded" else None,
            "error": "" if status != "failed" else "falha simulada",
        }

    def reply(self, status, payload, headers=None):
        if payload is None:
            body = b""
        else:
            body = json.dumps(payload).encode()
        self.send_response(status)
        if payload is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def reply_bytes(self, status, body, content_type, filename):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class FakeApi:
    """Starts the fake API on an ephemeral local port."""

    def __init__(
        self,
        *,
        csrf_available: bool = True,
        email: str = EMAIL,
        password: str = PASSWORD,
        reference_statuses: tuple[str, ...] = ("running", "succeeded"),
    ):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
        self.server.requests = []
        self.server.calls = []
        self.server.csrf_available = csrf_available
        self.server.csrf_token = CSRF_TOKEN
        self.server.email = email
        self.server.password = password
        self.server.reference_statuses = reference_statuses
        self.server.reference_polls = 0
        self.server.reference_started = False
        self.server.created_cases = None
        self.thread = threading.Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.01),
            daemon=True,
        )

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    @property
    def requests(self) -> list[str]:
        return self.server.requests

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.server.calls

    @property
    def csrf_token(self) -> str:
        return self.server.csrf_token

    def start(self) -> "FakeApi":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
