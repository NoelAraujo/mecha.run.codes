"""Teacher-facing ``/api/v1`` resources shared by the CLI and MCP server.

Every function receives the same :class:`~runcodes_cli.client.ApiClient`, so the
two entry points use the same cookie and the same routes as the web UI.  The
backend keeps authorizing each call; nothing here caches or bypasses a
permission decision.  Write helpers normalize the dates the API expects and
send only the fields the caller provided.
"""

import time
from datetime import datetime
from typing import Any
from urllib.parse import urlencode

from .client import ApiClient, Downloaded

TERMINAL_REFERENCE_STATUSES = frozenset({"succeeded", "failed", "cancelled"})


class InvalidInput(ValueError):
    """A local argument that cannot be translated into an API payload."""


class ReferenceTimeout(RuntimeError):
    """The reference run did not finish inside the caller's deadline."""

    def __init__(self, run: dict[str, Any], timeout: float):
        super().__init__(
            f"A execução de referência #{run.get('id', '?')} não terminou em "
            f"{timeout:g}s (situação atual: {run.get('status', '?')})."
        )
        self.run = run
        self.timeout = timeout


# ------------------------------------------------------------------ helpers


def iso_datetime(value: Any, field: str = "data") -> str:
    """Accepts ISO 8601 or ``datetime-local`` and returns ISO 8601."""
    text = str(value).strip()
    if not text:
        raise InvalidInput(f"Informe um valor para {field}.")
    normalized = text.replace(" ", "T")
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as error:
        raise InvalidInput(
            f"Data inválida para {field}: {value!r}. "
            "Use ISO 8601 (2026-11-01T12:00:00-03:00) ou datetime-local "
            "(2026-11-01T12:00)."
        ) from error
    return parsed.isoformat()


def iso_date(value: Any, field: str = "data") -> str:
    """Accepts a date or datetime and returns ``YYYY-MM-DD``."""
    return iso_datetime(value, field)[:10]


def int_list(value: Any, field: str = "lista de inteiros") -> list[int]:
    """Parses ``1,2,3`` or repeated values into a list of integers."""
    if isinstance(value, (list, tuple)):
        items = value
    else:
        items = str(value).replace(";", ",").split(",")
    result: list[int] = []
    for item in items:
        text = str(item).strip()
        if not text:
            continue
        try:
            result.append(int(text))
        except ValueError as error:
            raise InvalidInput(f"Valor inválido em {field}: {text!r}.") from error
    if not result:
        raise InvalidInput(f"Informe ao menos um inteiro em {field}.")
    return result


def _body(changes: dict[str, Any], date_fields: tuple[str, ...]) -> dict[str, Any]:
    payload = {key: value for key, value in changes.items() if value is not None}
    for field in date_fields:
        if field in payload:
            payload[field] = iso_datetime(payload[field], field)
    return payload


def _query(**values: Any) -> str:
    pairs = [(key, value) for key, value in values.items() if value is not None]
    if not pairs:
        return ""
    return "?" + urlencode(pairs)


# --------------------------------------------------------------- account/read


def profile(client: ApiClient) -> object:
    """Account behind the current session (``GET /teaching/profile``)."""
    return client.get("/teaching/profile")


def offerings(client: ApiClient) -> object:
    """Offerings the account can read (``GET /offerings``)."""
    return client.get("/offerings")


def offering(client: ApiClient, turma: int) -> object:
    """Teacher view of an offering (``GET /teaching/offerings/{id}``)."""
    return client.get(f"/teaching/offerings/{turma}")


def update_offering(client: ApiClient, turma: int, changes: dict[str, Any]) -> object:
    """Edits a class (``PATCH /teaching/offerings/{id}``)."""
    payload = {key: value for key, value in changes.items() if value is not None}
    if "end_date" in payload:
        payload["end_date"] = iso_date(payload["end_date"], "end_date")
    return client.patch(f"/teaching/offerings/{turma}", data=payload)


def enrollments(client: ApiClient, turma: int) -> object:
    """Class participants (``GET /offerings/{id}/enrollments``)."""
    return client.get(f"/offerings/{turma}/enrollments")


def add_enrollment(
    client: ApiClient,
    turma: int,
    email: str,
    role: int = 0,
    banned: bool = False,
) -> object:
    """Creates/updates a participant (``POST /offerings/{id}/enrollments``)."""
    if not email.strip():
        raise InvalidInput("Informe o e-mail do participante.")
    return client.post(
        f"/offerings/{turma}/enrollments",
        data={"email": email.strip(), "role": role, "banned": banned},
    )


def offering_mail(client: ApiClient, turma: int) -> object:
    """Mail outbox of a class (``GET /offerings/{id}/teaching/mail``)."""
    return client.get(f"/offerings/{turma}/teaching/mail")


def send_offering_mail(
    client: ApiClient, turma: int, subject: str, message: str
) -> object:
    """Queues/sends class mail (``POST /offerings/{id}/teaching/mail``)."""
    if not subject.strip():
        raise InvalidInput("Informe o assunto da mensagem.")
    if not message.strip():
        raise InvalidInput("Informe a mensagem.")
    return client.post(
        f"/offerings/{turma}/teaching/mail",
        data={"subject": subject.strip(), "message": message},
    )


# ------------------------------------------------------------------ exercises


def exercises(client: ApiClient, turma: int) -> object:
    """Exercises of an offering (``GET /offerings/{id}/exercises``)."""
    return client.get(f"/offerings/{turma}/exercises")


def archived_exercises(client: ApiClient, turma: int) -> object:
    """Archived exercises (``GET /offerings/{id}/teaching/archived``)."""
    return client.get(f"/offerings/{turma}/teaching/archived")


def exercise(client: ApiClient, exercise_id: int) -> object:
    """Exercise detail (``GET /exercises/{id}``)."""
    return client.get(f"/exercises/{exercise_id}")


def exercise_config(client: ApiClient, exercise_id: int) -> object:
    """Editable exercise configuration (``GET /exercises/{id}/teaching/config``)."""
    return client.get(f"/exercises/{exercise_id}/teaching/config")


def offering_formats(client: ApiClient, turma: int) -> object:
    """Allowed submission formats (``GET /offerings/{id}/teaching/formats``)."""
    return client.get(f"/offerings/{turma}/teaching/formats")


def _exercise_body(changes: dict[str, Any]) -> dict[str, Any]:
    payload = _body(changes, ("open_date", "deadline"))
    if "allowed_files" in payload:
        payload["allowed_files"] = int_list(payload["allowed_files"], "allowed_files")
    if "max_submissions" in changes:
        value = changes["max_submissions"]
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 1000):
            raise InvalidInput("max_submissions deve ser um inteiro entre 1 e 1000 ou null.")
        payload["max_submissions"] = value
    return payload


def create_exercise(
    client: ApiClient, turma: int, changes: dict[str, Any]
) -> object:
    """Creates an exercise (``POST /offerings/{id}/exercises``)."""
    payload = _exercise_body(changes)
    missing = [
        name
        for name in ("title", "open_date", "deadline", "allowed_files")
        if name not in payload
    ]
    if missing:
        raise InvalidInput(
            "Campos obrigatórios ausentes para criar o exercício: "
            + ", ".join(missing)
            + "."
        )
    return client.post(f"/offerings/{turma}/exercises", data=payload)


def update_exercise(
    client: ApiClient, exercise_id: int, changes: dict[str, Any]
) -> object:
    """Edits an exercise (``PATCH /exercises/{id}``)."""
    payload = _exercise_body(changes)
    if not payload:
        raise InvalidInput("Informe ao menos um campo para editar o exercício.")
    return client.patch(f"/exercises/{exercise_id}", data=payload)


def archive_exercise(client: ApiClient, exercise_id: int, archived: bool) -> object:
    """Archives/restores an exercise (``POST /exercises/{id}/teaching/archive``)."""
    return client.post(
        f"/exercises/{exercise_id}/teaching/archive", data={"archived": archived}
    )


def exercise_sources(
    client: ApiClient, turma: int, search: str | None = None
) -> object:
    """Exercises available to copy into a class."""
    return client.get(
        f"/offerings/{turma}/teaching/sources" + _query(search=search)
    )


def copy_exercise(
    client: ApiClient,
    turma: int,
    source_id: int,
    open_date: Any,
    deadline: Any,
    show_before_opening: bool | None = None,
) -> object:
    """Copies a source exercise into a class (``POST .../teaching/sources``)."""
    payload: dict[str, Any] = {
        "source_id": source_id,
        "open_date": iso_datetime(open_date, "abertura"),
        "deadline": iso_datetime(deadline, "prazo"),
    }
    if show_before_opening is not None:
        payload["show_before_opening"] = show_before_opening
    return client.post(f"/offerings/{turma}/teaching/sources", data=payload)


# ---------------------------------------------------------------------- cases


def cases(client: ApiClient, exercise_id: int) -> object:
    """Test cases of an exercise (``GET /exercises/{id}/teaching/cases``)."""
    return client.get(f"/exercises/{exercise_id}/teaching/cases")


def create_cases(
    client: ApiClient, exercise_id: int, rows: list[dict[str, Any]]
) -> object:
    """Creates up to 25 cases in one request (``POST .../teaching/cases``)."""
    if not rows:
        raise InvalidInput("Informe ao menos um caso.")
    return client.post(
        f"/exercises/{exercise_id}/teaching/cases", data={"cases": rows}
    )


def update_case(
    client: ApiClient,
    exercise_id: int,
    case_id: int,
    changes: dict[str, Any],
) -> object:
    """Edits a case (``PATCH .../teaching/cases/{case_id}``)."""
    payload = {key: value for key, value in changes.items() if value is not None}
    if not payload:
        raise InvalidInput("Informe ao menos um campo para editar o caso.")
    return client.patch(
        f"/exercises/{exercise_id}/teaching/cases/{case_id}", data=payload
    )


def delete_case(client: ApiClient, exercise_id: int, case_id: int) -> object:
    """Removes a case (``DELETE .../teaching/cases/{case_id}``)."""
    return client.delete(f"/exercises/{exercise_id}/teaching/cases/{case_id}")


def import_cases(
    client: ApiClient,
    exercise_id: int,
    filename: str,
    content: bytes,
) -> object:
    """Queues a CSV import (``POST .../teaching/cases/import``)."""
    return client.post(
        f"/exercises/{exercise_id}/teaching/cases/import",
        files={"file": (filename, content)},
    )


# ---------------------------------------------------------------- submissions


def submissions(
    client: ApiClient, exercicio: int, equipe: bool = False
) -> object:
    """Submissions of an exercise, student view or teaching view."""
    path = (
        f"/exercises/{exercicio}/teaching/results"
        if equipe
        else f"/exercises/{exercicio}/history"
    )
    return client.get(path)


def submission(client: ApiClient, submission_id: int) -> object:
    """Submission detail (``GET /submissions/{id}``)."""
    return client.get(f"/submissions/{submission_id}")


def progress(client: ApiClient, turma: int, exercicio: int | None = None) -> object:
    """Historical statistics of an offering, optionally filtered by exercise.

    Uses ``GET /offerings/{id}/teaching/statistics/history``, which the API
    restricts to the offering teacher or an administrator.  ``exercise`` is the
    API's optional ``?exercise=`` filter over the same window.
    """
    return client.get(
        f"/offerings/{turma}/teaching/statistics/history",
        params={"exercise": exercicio},
    )


def submission_cases(client: ApiClient, submission_id: int) -> object:
    """Per-case results of a submission (``GET /submissions/{id}/cases``)."""
    return client.get(f"/submissions/{submission_id}/cases")


def requeue_submission(client: ApiClient, submission_id: int) -> object:
    """Requeues one submission (``POST /submissions/{id}/teaching/requeue``)."""
    return client.post(f"/submissions/{submission_id}/teaching/requeue")


def requeue_all(client: ApiClient, exercise_id: int) -> object:
    """Queues a regrade job (``POST /exercises/{id}/teaching/jobs``)."""
    return client.post(
        f"/exercises/{exercise_id}/teaching/jobs", data={"kind": "regrade"}
    )


def grade_submission(
    client: ApiClient, submission_id: int, score: float
) -> object:
    """Sets a manual grade (``PATCH /submissions/{id}/teaching/grade``)."""
    numeric = float(score)
    if not 0 <= numeric <= 10:
        raise InvalidInput("A nota deve ficar entre 0 e 10.")
    if round(numeric, 2) != numeric:
        raise InvalidInput("A nota aceita no máximo duas casas decimais.")
    return client.patch(
        f"/submissions/{submission_id}/teaching/grade",
        data={"score": score},
    )


def submission_comments(client: ApiClient, submission_id: int) -> object:
    """Teaching comments of a submission (``GET /submissions/{id}/comments``)."""
    return client.get(f"/submissions/{submission_id}/comments")


def comment_submission(
    client: ApiClient, submission_id: int, text: str
) -> object:
    """Adds a teaching comment (``POST /submissions/{id}/comments``)."""
    if not text.strip():
        raise InvalidInput("Informe o texto do comentário.")
    return client.post(
        f"/submissions/{submission_id}/comments", data={"text": text}
    )


# ------------------------------------------------------------ reference runs


def reference_preflight(
    client: ApiClient, exercise_id: int, filename: str, content: bytes
) -> object:
    """Checks cases and upload format before running a reference solution."""
    return client.post(
        f"/exercises/{exercise_id}/teaching/reference-preflight",
        files={"file": (filename, content)},
    )


def reference_runs(client: ApiClient, exercise_id: int) -> object:
    """Recent reference runs (``GET .../teaching/reference-runs``)."""
    return client.get(f"/exercises/{exercise_id}/teaching/reference-runs")


def create_reference_run(
    client: ApiClient, exercise_id: int, filename: str, content: bytes
) -> object:
    """Uploads a reference solution (``POST .../teaching/reference-runs``)."""
    return client.post(
        f"/exercises/{exercise_id}/teaching/reference-runs",
        files={"file": (filename, content)},
    )


def reference_run(client: ApiClient, exercise_id: int, run_id: int) -> object:
    """Reference run detail (``GET .../reference-runs/{run_id}``)."""
    return client.get(
        f"/exercises/{exercise_id}/teaching/reference-runs/{run_id}"
    )


def wait_reference(
    client: ApiClient,
    exercise_id: int,
    run_id: int,
    *,
    timeout: float = 120.0,
    interval: float = 2.0,
) -> object:
    """Polls a reference run until it succeeds, fails or times out."""
    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        run = reference_run(client, exercise_id, run_id)
        status = run.get("status") if isinstance(run, dict) else None
        if status in TERMINAL_REFERENCE_STATUSES:
            return run
        if time.monotonic() >= deadline:
            raise ReferenceTimeout(run if isinstance(run, dict) else {}, timeout)
        time.sleep(max(0.0, float(interval)))


def cancel_reference_run(
    client: ApiClient, exercise_id: int, run_id: int
) -> object:
    """Requests cancellation of a reference run."""
    return client.post(
        f"/exercises/{exercise_id}/teaching/reference-runs/{run_id}/cancel"
    )


# ------------------------------------------------------------------- exports


def results_csv(
    client: ApiClient,
    exercise_id: int,
    out: str | None,
) -> Downloaded:
    """Grades CSV (``GET /exercises/{id}/teaching/results.csv``)."""
    return client.download(
        f"/exercises/{exercise_id}/teaching/results.csv", out
    )


def submissions_zip(
    client: ApiClient,
    exercise_id: int,
    out: str | None,
) -> Downloaded:
    """Submission ZIP (``GET /exercises/{id}/teaching/submissions.zip``)."""
    return client.download(
        f"/exercises/{exercise_id}/teaching/submissions.zip", out
    )


# ---------------------------------------------------------------------- lists


def exercise_lists(client: ApiClient, turma: int) -> object:
    """Lists of a class (``GET /offerings/{id}/exercise-lists``)."""
    return client.get(f"/offerings/{turma}/exercise-lists")


def exercise_list(client: ApiClient, list_id: int) -> object:
    """List detail (``GET /exercise-lists/{id}``)."""
    return client.get(f"/exercise-lists/{list_id}")


def create_exercise_list(
    client: ApiClient, turma: int, changes: dict[str, Any]
) -> object:
    """Creates a draft list (``POST /offerings/{id}/exercise-lists``)."""
    payload = _body(changes, ("open_date", "deadline"))
    missing = [
        name for name in ("title", "open_date", "deadline") if name not in payload
    ]
    if missing:
        raise InvalidInput(
            "Campos obrigatórios ausentes para criar a lista: "
            + ", ".join(missing)
            + "."
        )
    return client.post(f"/offerings/{turma}/exercise-lists", data=payload)


def update_exercise_list(
    client: ApiClient, list_id: int, changes: dict[str, Any]
) -> object:
    """Edits a draft list (``PATCH /exercise-lists/{id}``)."""
    payload = _body(changes, ("open_date", "deadline"))
    if not any(key in payload for key in ("title", "description", "open_date", "deadline")):
        raise InvalidInput("Informe ao menos um campo para editar a lista.")
    return client.patch(f"/exercise-lists/{list_id}", data=payload)


def add_exercise_list_item(
    client: ApiClient,
    list_id: int,
    exercise_id: int,
    expected_revision: int | None = None,
) -> object:
    """Appends an exercise to a draft list (``POST /exercise-lists/{id}/items``)."""
    payload: dict[str, Any] = {"exercise_id": exercise_id}
    if expected_revision is not None:
        payload["expected_revision"] = expected_revision
    return client.post(f"/exercise-lists/{list_id}/items", data=payload)


def set_exercise_list_items(
    client: ApiClient,
    list_id: int,
    exercise_ids: list[int],
    expected_revision: int | None = None,
) -> object:
    """Replaces the composition/order (``PUT /exercise-lists/{id}/items``)."""
    payload: dict[str, Any] = {"exercise_ids": exercise_ids}
    if expected_revision is not None:
        payload["expected_revision"] = expected_revision
    return client.put(f"/exercise-lists/{list_id}/items", data=payload)


def publish_exercise_list(
    client: ApiClient,
    list_id: int,
    expected_revision: int | None = None,
) -> object:
    """Publishes a draft list (``POST /exercise-lists/{id}/publish``)."""
    payload: dict[str, Any] = {}
    if expected_revision is not None:
        payload["expected_revision"] = expected_revision
    return client.post(f"/exercise-lists/{list_id}/publish", data=payload)


def delete_exercise_list(
    client: ApiClient,
    list_id: int,
    expected_revision: int | None = None,
) -> object:
    """Deletes a list (``DELETE /exercise-lists/{id}``)."""
    query = _query(expected_revision=expected_revision)
    return client.delete(f"/exercise-lists/{list_id}{query}")


def delete_exercise_list_item(
    client: ApiClient,
    list_id: int,
    exercise_id: int,
    expected_revision: int | None = None,
) -> object:
    """Removes one exercise from a draft list."""
    query = _query(expected_revision=expected_revision)
    return client.delete(
        f"/exercise-lists/{list_id}/items/{exercise_id}{query}"
    )


# ---------------------------------------------------------------- attachments


def auxiliary_files(client: ApiClient, exercise_id: int) -> object:
    """Auxiliary files of an exercise (``GET .../teaching/auxiliary``)."""
    return client.get(f"/exercises/{exercise_id}/teaching/auxiliary")


def upload_auxiliary(
    client: ApiClient, exercise_id: int, filename: str, content: bytes
) -> object:
    """Uploads an auxiliary file (``POST .../teaching/auxiliary``)."""
    return client.post(
        f"/exercises/{exercise_id}/teaching/auxiliary",
        files={"file": (filename, content)},
    )


def download_auxiliary(
    client: ApiClient,
    exercise_id: int,
    file_id: int,
    out: str | None = None,
) -> Downloaded:
    """Downloads an auxiliary file (``GET .../auxiliary/{file_id}``)."""
    return client.download(
        f"/exercises/{exercise_id}/teaching/auxiliary/{file_id}", out
    )


def delete_auxiliary(
    client: ApiClient, exercise_id: int, file_id: int
) -> object:
    """Removes an auxiliary file (``DELETE .../auxiliary/{file_id}``)."""
    return client.delete(
        f"/exercises/{exercise_id}/teaching/auxiliary/{file_id}"
    )


# -------------------------------------------------------------------- library


def library_exercises(
    client: ApiClient,
    *,
    search: str | None = None,
    extensions: list[str] | None = None,
    offering: int | None = None,
) -> object:
    """Public exercise library (``GET /library/exercises``)."""
    params: dict[str, Any] = {}
    if search:
        params["search"] = search
    if extensions:
        params["extension"] = ",".join(
            str(item).strip().lower().removeprefix(".") for item in extensions
        )
    if offering is not None:
        params["offering"] = offering
    return client.get("/library/exercises", params=params)


def library_offerings(client: ApiClient) -> object:
    """Classes the account may copy into (``GET /library/offerings``)."""
    return client.get("/library/offerings")


def library_formats(client: ApiClient) -> object:
    """Formats available in the library (``GET /library/formats``)."""
    return client.get("/library/formats")


def copy_library_exercise(
    client: ApiClient,
    exercise_id: int,
    offering_id: int,
    open_date: Any,
    deadline: Any,
    show_before_opening: bool | None = None,
) -> object:
    """Copies a public exercise into a class (``POST /library/.../copy``)."""
    payload: dict[str, Any] = {
        "offering_id": offering_id,
        "open_date": iso_datetime(open_date, "abertura"),
        "deadline": iso_datetime(deadline, "prazo"),
    }
    if show_before_opening is not None:
        payload["show_before_opening"] = show_before_opening
    return client.post(
        f"/library/exercises/{exercise_id}/copy", data=payload
    )


# ------------------------------------------------ class flows & Stage 10 APIs


def tokens(client: ApiClient) -> object:
    """Personal API tokens of the current user (``GET /auth/tokens``)."""
    return client.get("/auth/tokens")


def create_token(
    client: ApiClient,
    name: str,
    scopes: list[str] | None = None,
    expires_in_days: int | None = None,
) -> object:
    """Creates a revocable personal API token (``POST /auth/tokens``)."""
    payload: dict[str, Any] = {"name": name}
    if scopes is not None:
        payload["scopes"] = scopes
    if expires_in_days is not None:
        payload["expires_in_days"] = expires_in_days
    return client.post("/auth/tokens", data=payload)


def revoke_token(client: ApiClient, token_id: int) -> object:
    """Revokes a personal API token (``DELETE /auth/tokens/{id}``)."""
    return client.delete(f"/auth/tokens/{token_id}")


def offering_progress(client: ApiClient, turma: int) -> object:
    """Student or staff progress summary (``GET /offerings/{id}/progress``)."""
    return client.get(f"/offerings/{turma}/progress")


def prepare_publish_plan(
    client: ApiClient, lista: int, expected_revision: int | None = None
) -> object:
    """Creates a web-approval plan to publish a list."""
    payload = (
        {"expected_revision": expected_revision}
        if expected_revision is not None
        else {}
    )
    return client.post(f"/exercise-lists/{lista}/publish-plans", data=payload)


def action_plan(client: ApiClient, plan_id: str) -> object:
    """Fetches an action plan (``GET /action-plans/{id}``)."""
    return client.get(f"/action-plans/{plan_id}")


def approve_action_plan(client: ApiClient, plan_id: str) -> object:
    """Approves and executes an action plan (``POST /action-plans/{id}/approve``)."""
    return client.post(f"/action-plans/{plan_id}/approve", data={})


def rotate_enrollment_code(
    client: ApiClient, turma: int, open_enroll: bool | None = None
) -> object:
    """Generates a new unique enrollment code for the offering."""
    payload = {"open": open_enroll} if open_enroll is not None else {}
    return client.post(
        f"/offerings/{turma}/teaching/enrollment-code/rotate", data=payload
    )


def bulk_enrollments(
    client: ApiClient, turma: int, items: list[dict[str, Any]]
) -> object:
    """Enrolls, bans, unbans or removes participants in bulk."""
    return client.post(f"/offerings/{turma}/enrollments/bulk", data={"items": items})


def export_offering_grades(
    client: ApiClient, turma: int, out: str | None = None
) -> Downloaded:
    """Exports consolidated class grades CSV (``GET /offerings/{id}/teaching/results.csv``)."""
    return client.download(f"/offerings/{turma}/teaching/results.csv", out)


def export_cases_zip(
    client: ApiClient, exercicio: int, out: str | None = None
) -> Downloaded:
    """Exports exercise test cases ZIP (``GET /exercises/{id}/teaching/cases.zip``)."""
    return client.download(f"/exercises/{exercicio}/teaching/cases.zip", out)


def delete_exercise(
    client: ApiClient, exercicio: int, confirmation: str
) -> object:
    """Permanently deletes an exercise without deliveries (``DELETE /exercises/{id}``)."""
    return client.delete(
        f"/exercises/{exercicio}", data={"confirmation": confirmation}
    )
