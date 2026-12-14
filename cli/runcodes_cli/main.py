"""Teacher CLI for the run.codes API.

The project uses only the standard library.  It talks to the same ``/api/v1``
endpoints as the web UI and prints either a table or ``--json``.  The API keeps
authorizing every call: write commands require the account to be a teacher of
the class (or an administrator) and fail with a clear message otherwise.

``runcodes mcp`` starts the local MCP server over stdio (see
:mod:`runcodes_cli.mcp`), sharing the same client and cookie.  ``runcodes
login``/``logout`` manage the local session file (cookie only, mode ``0600``).
"""

import argparse
import base64
import getpass
import json
import os
import re
import stat
import sys
import unicodedata
import zipfile
from pathlib import Path
from typing import Any

from . import resources, session_store
from .client import ApiClient, ApiError, Downloaded
from .resources import InvalidInput, ReferenceTimeout

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_API = 4
EXIT_NETWORK = 5
EXIT_TIMEOUT = 6

MAX_CASE_BYTES = 1_000_000
MAX_CASE_ZIP_BYTES = 5_000_000
MAX_CASE_ZIP_FILES = 200
SAFE_CASE_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")

ROLE_LABELS = {0: "aluno", 1: "monitor", 2: "professor"}

# Legacy ``commits.status`` values documented by the API statistics module.
STATUS_LABELS = {
    0: "Na fila",
    1: "Compilando",
    2: "Executando",
    3: "Executando",
    4: "Corrigida",
    5: "Concluída",
    6: "Erro de execução",
    7: "Aguardando nota manual",
    9: "Erro do corretor",
    10: "Executando",
    11: "Na fila",
}

COMMAND_HINTS = {
    "turmas": "A conta precisa participar da turma; configurar e enviar e-mail exige professor.",
    "exercicios": "Confira se o exercício pertence a uma turma sua e já foi aberto.",
    "casos": "Casos de teste exigem ser professor da turma do exercício.",
    "submissoes": "Confira se o exercício ou a entrega pertence a uma turma sua.",
    "entrega": "Confira se a entrega pertence a uma turma sua.",
    "progresso": "A estatística histórica exige ser professor da turma ou administrador.",
    "referencia": "A referência exige ser professor da turma e um exercício com casos.",
    "exportar": "Confira o vínculo de professor e o limite de 100 entregas no ZIP.",
    "listas": "Listas de exercícios exigem ser professor da turma.",
    "anexos": "Arquivos auxiliares exigem ser professor da turma do exercício.",
    "biblioteca": "Copiar da biblioteca exige ser professor da turma de destino.",
    "api": "A rota é autorizada exatamente como na web; confira o vínculo e o CSRF.",
}


# --------------------------------------------------------------- formatting


def value_or_blank(value: Any) -> str:
    return "" if value is None else str(value)


def text_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "sim" if value else "não"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def status_label(status: Any) -> str:
    if status is None:
        return ""
    return STATUS_LABELS.get(status, str(status))


def role_label(role: Any) -> str:
    try:
        return ROLE_LABELS.get(int(role), str(role))
    except (TypeError, ValueError):
        return value_or_blank(role)


def print_table(headers: tuple[str, ...], rows: list[tuple[Any, ...]]) -> None:
    widths = [len(header) for header in headers]
    for row in rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(text_value(value)))
    print("  ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    for row in rows:
        print(
            "  ".join(
                text_value(value).ljust(widths[index])
                for index, value in enumerate(row)
            )
        )


def emit(
    payload: Any,
    as_json: bool,
    *,
    rows: list[tuple[Any, ...]] | None = None,
    headers: tuple[str, ...] = (),
    message: str | None = None,
) -> None:
    if as_json:
        print(
            json.dumps(
                payload if payload is not None else {"ok": True},
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    if rows is not None:
        print_table(headers, rows)
        return
    if message:
        print(message)
        return
    if isinstance(payload, dict):
        print_pairs(payload)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def print_pairs(payload: dict[str, Any]) -> None:
    rows = [(key, text_value(value)) for key, value in payload.items()]
    print_table(("campo", "valor"), rows)


def emit_download(downloaded: Downloaded, as_json: bool) -> None:
    payload = {
        "arquivo": downloaded.path,
        "nome": downloaded.filename,
        "bytes": downloaded.size,
    }
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"Salvo em {downloaded.path} "
            f"({downloaded.size} bytes, nome sugerido {downloaded.filename})."
        )


def read_bytes(path: str, label: str = "arquivo") -> tuple[str, bytes]:
    target = Path(path).expanduser()
    try:
        return target.name, target.read_bytes()
    except OSError as error:
        raise InvalidInput(f"Não foi possível ler o {label} {target}: {error}") from error


def require_out(path: str | None, command: str) -> str:
    if not path:
        raise InvalidInput(f"Informe --out com o destino do arquivo para {command}.")
    return path


# ------------------------------------------------------------------- helpers


def build_args_json(raw: str | None) -> Any:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as error:
        raise InvalidInput(
            f"--data não é JSON válido: {error.msg} (linha {error.lineno}, "
            f"coluna {error.colno})."
        ) from error


def build_args_files(values: list[str] | None) -> dict[str, Any] | None:
    if not values:
        return None
    files: dict[str, Any] = {}
    for value in values:
        field, separator, path = value.partition("=")
        if not separator or not field.strip() or not path.strip():
            raise InvalidInput(
                f"--file espera campo=arquivo; recebido {value!r}."
            )
        files[field.strip()] = path.strip()
    return files


def case_content(
    *,
    inline: str | None,
    file_path: str | None,
    binary: bool,
    label: str,
) -> tuple[str, Any] | None:
    """Returns ``(field, value)`` for a case input/output or ``None``."""
    if inline is not None and file_path is not None:
        raise InvalidInput(
            f"Use texto ou arquivo para {label}, não os dois ao mesmo tempo."
        )
    if inline is not None:
        if binary:
            return f"{label}_base64", base64.b64encode(
                inline.encode("utf-8")
            ).decode("ascii")
        return label, inline
    if file_path is not None:
        _, raw = read_bytes(file_path, f"{label} do caso")
        if binary:
            return f"{label}_base64", base64.b64encode(raw).decode("ascii")
        try:
            return label, raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise InvalidInput(
                f"O arquivo de {label} não é UTF-8. Use a saída binária "
                "(--saida-tipo 3) para enviar bytes."
            ) from error
    return None


def collect_case_changes(args: argparse.Namespace) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    output_type = args.saida_tipo
    binary_output = output_type == 3
    entry = case_content(
        inline=args.entrada,
        file_path=args.entrada_file,
        binary=False,
        label="input",
    )
    if entry is not None:
        changes[entry[0]] = entry[1]
    output = case_content(
        inline=args.saida,
        file_path=args.saida_file,
        binary=binary_output,
        label="output",
    )
    if output is not None:
        changes[output[0]] = output[1]
    if args.segundos is not None:
        changes["seconds"] = args.segundos
    if args.peso is not None:
        if not 0 <= args.peso <= 100:
            raise InvalidInput("--peso deve ficar entre 0 e 100.")
        changes["weight"] = args.peso
    if output_type is not None:
        changes["output_type"] = output_type
    if args.erro_abs is not None:
        changes["abs_error"] = args.erro_abs
    if args.mostrar_entrada is not None:
        changes["show_input"] = args.mostrar_entrada
    if args.mostrar_saida_esperada is not None:
        changes["show_expected_output"] = args.mostrar_saida_esperada
    if args.mostrar_saida_usuario is not None:
        changes["show_user_output"] = args.mostrar_saida_usuario
    return changes


def csv_from_zip(path: Path) -> tuple[str, bytes]:
    try:
        with zipfile.ZipFile(path) as archive:
            members = [
                name
                for name in archive.namelist()
                if name.lower().endswith(".csv") and not name.endswith("/")
            ]
            if not members:
                raise InvalidInput(
                    f"O ZIP {path} não contém um arquivo CSV de casos."
                )
            if len(members) > 1:
                raise InvalidInput(
                    f"O ZIP {path} tem mais de um CSV ({', '.join(members)}); "
                    "envie um ZIP com um único CSV."
                )
            content = archive.read(members[0])
    except zipfile.BadZipFile as error:
        raise InvalidInput(f"O arquivo {path} não é um ZIP válido.") from error
    except OSError as error:
        raise InvalidInput(f"Não foi possível ler o ZIP {path}: {error}") from error
    return Path(members[0]).name or "casos.csv", content


def cases_from_zip(path: Path) -> list[tuple[dict[str, Any], int]]:
    """Read the web UI's case ZIP layout and return API rows with decoded sizes."""
    try:
        if path.stat().st_size > MAX_CASE_ZIP_BYTES:
            raise InvalidInput("O ZIP de casos não pode exceder 5 MB.")
        with zipfile.ZipFile(path) as archive:
            infos = [info for info in archive.infolist() if not info.is_dir()]
            if not infos:
                raise InvalidInput("O ZIP não contém casos de teste.")
            if len(infos) > MAX_CASE_ZIP_FILES:
                raise InvalidInput("O ZIP de casos pode conter no máximo 200 arquivos.")

            groups: dict[str, dict[str, Any]] = {}
            normalized_names: set[str] = set()
            expanded_total = 0
            for info in infos:
                name = info.filename
                parts = name.split("/")
                if (
                    name.startswith("/")
                    or "\\" in name
                    or ":" in name
                    or any(ord(char) < 32 for char in name)
                    or len(parts) > 12
                    or any(not part or part in (".", "..") for part in parts)
                ):
                    raise InvalidInput(f"Caminho inválido no ZIP: {name!r}.")
                normalized = unicodedata.normalize("NFC", name).casefold()
                if normalized in normalized_names:
                    raise InvalidInput(f"O ZIP contém nomes duplicados: {name!r}.")
                normalized_names.add(normalized)
                mode = info.external_attr >> 16
                if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
                    raise InvalidInput(f"O ZIP contém um arquivo especial: {name!r}.")
                if info.flag_bits & 1:
                    raise InvalidInput("O ZIP de casos não pode ser protegido por senha.")
                if info.file_size > MAX_CASE_ZIP_BYTES:
                    raise InvalidInput("Um arquivo do ZIP excede o limite de 5 MB.")

                # Read bounded chunks instead of trusting ZIP metadata (zip bombs).
                content = bytearray()
                with archive.open(info) as member:
                    while chunk := member.read(64 * 1024):
                        content.extend(chunk)
                        expanded_total += len(chunk)
                        if expanded_total > MAX_CASE_ZIP_BYTES:
                            raise InvalidInput("O conteúdo descompactado do ZIP excede 5 MB.")
                data = bytes(content)

                file_match = re.fullmatch(r"(.+)\.(input|expected)/([^/]+)", name, re.I)
                stream_match = re.fullmatch(r"(.+)\.(in|out)", name, re.I)
                if file_match:
                    stem, kind, filename = file_match.groups()
                    if not SAFE_CASE_FILENAME.fullmatch(filename):
                        raise InvalidInput(f"Use um nome simples para o arquivo de caso: {name!r}.")
                    field = "input_file" if kind.lower() == "input" else "expected_file"
                    row = groups.setdefault(stem.casefold(), {"name": stem})
                    if field in row:
                        raise InvalidInput(f"O caso {stem!r} tem mais de um arquivo {kind.lower()}.")
                    row[field] = (filename, data)
                    continue
                if stream_match:
                    stem, kind = stream_match.groups()
                    row = groups.setdefault(stem.casefold(), {"name": stem})
                    field = "stdin" if kind.lower() == "in" else "stdout"
                    if field in row:
                        raise InvalidInput(f"O caso {stem!r} tem {field} duplicado.")
                    row[field] = data
                    continue
                raise InvalidInput(
                    f"Arquivo {name!r} sem padrão de caso. Use N.in/N.out e, para arquivos, "
                    "N.input/nome.txt ou N.expected/nome.txt."
                )
    except zipfile.BadZipFile as error:
        raise InvalidInput(f"O arquivo {path} não é um ZIP válido.") from error
    except (OSError, RuntimeError, zipfile.LargeZipFile) as error:
        raise InvalidInput(f"Não foi possível ler o ZIP {path}: {error}") from error

    if not groups:
        raise InvalidInput("O ZIP não contém casos de teste.")

    def text(data: bytes, label: str) -> str:
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise InvalidInput(f"O arquivo {label!r} não está codificado em UTF-8.") from error

    def natural_key(value: str) -> list[object]:
        return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", value)]

    result: list[tuple[dict[str, Any], int]] = []
    for row in sorted(groups.values(), key=lambda item: natural_key(item["name"])):
        stdin = row.get("stdin")
        stdout = row.get("stdout")
        input_file = row.get("input_file")
        expected_file = row.get("expected_file")
        if (stdin is not None) == (input_file is not None):
            raise InvalidInput(f"O caso {row['name']!r} precisa de exatamente uma entrada (.in ou .input/).")
        if (stdout is not None) == (expected_file is not None):
            raise InvalidInput(f"O caso {row['name']!r} precisa de exatamente uma saída (.out ou .expected/).")
        size = sum(
            len(value) for value in (stdin, stdout, input_file[1] if input_file else None, expected_file[1] if expected_file else None)
            if value is not None
        )
        if size > MAX_CASE_BYTES:
            raise InvalidInput(f"A entrada e saída esperada do caso {row['name']!r} excedem 1 MB.")
        if stdin is not None and len(stdin) > 100_000:
            raise InvalidInput(f"A entrada stdin do caso {row['name']!r} excede 100 KB.")
        if stdout is not None and len(stdout) > 100_000:
            raise InvalidInput(f"A saída stdout do caso {row['name']!r} excede 100 KB.")
        payload: dict[str, Any] = {}
        if input_file:
            filename, data = input_file
            payload.update(input_type=2, input_filename=filename, input_base64=base64.b64encode(data).decode("ascii"))
            text(data, f"{row['name']}.input/{filename}")
        else:
            payload["input"] = text(stdin, f"{row['name']}.in")
        if expected_file:
            filename, data = expected_file
            payload.update(output_type=4, output_filename=filename, output_base64=base64.b64encode(data).decode("ascii"))
            text(data, f"{row['name']}.expected/{filename}")
        else:
            payload["output"] = text(stdout, f"{row['name']}.out")
        result.append((payload, size))
    return result


def import_payload(args: argparse.Namespace) -> tuple[str, bytes]:
    if args.texto is not None:
        return "casos.csv", args.texto.encode("utf-8")
    if not args.file:
        raise InvalidInput(
            "Informe --file com um CSV/ZIP de casos ou --texto com o CSV inline."
        )
    path = Path(args.file).expanduser()
    if not path.exists():
        raise InvalidInput(f"Arquivo não encontrado: {path}")
    if path.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(path) as archive:
                files = [info for info in archive.infolist() if not info.is_dir()]
                csv_files = [info for info in files if info.filename.lower().endswith(".csv")]
        except zipfile.BadZipFile as error:
            raise InvalidInput(f"O arquivo {path} não é um ZIP válido.") from error
        if len(files) == 1 and len(csv_files) == 1:
            return csv_from_zip(path)
        raise InvalidInput("Este ZIP contém casos por arquivo, não um CSV único.")
    if path.suffix.lower() not in (".csv", ".txt"):
        raise InvalidInput(
            "A importação aceita CSV, TXT (texto CSV) ou ZIP com um CSV dentro."
        )
    try:
        content = path.read_bytes()
    except OSError as error:
        raise InvalidInput(f"Não foi possível ler {path}: {error}") from error
    name = path.name if path.suffix.lower() == ".csv" else f"{path.stem}.csv"
    return name, content


def exercise_changes(args: argparse.Namespace, *, create: bool) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    if args.titulo is not None:
        changes["title"] = args.titulo
    if args.descricao is not None:
        changes["description"] = args.descricao
    if args.tipo is not None:
        changes["type"] = args.tipo
    if args.abertura is not None:
        changes["open_date"] = args.abertura
    if args.prazo is not None:
        changes["deadline"] = args.prazo
    if args.formatos is not None:
        changes["allowed_files"] = resources.int_list(args.formatos, "--formatos")
    if args.mostrar_antes is not None:
        changes["show_before_opening"] = args.mostrar_antes
    if args.markdown is not None:
        changes["markdown"] = args.markdown
    if args.publico is not None:
        changes["public"] = args.publico
    if args.limite_submissoes is not None and args.sem_limite_submissoes:
        raise InvalidInput(
            "Use --limite-submissoes ou --sem-limite-submissoes, não ambos."
        )
    if args.sem_limite_submissoes:
        changes["max_submissions"] = None
    elif args.limite_submissoes is not None:
        if not 1 <= args.limite_submissoes <= 1000:
            raise InvalidInput("--limite-submissoes deve ficar entre 1 e 1000.")
        changes["max_submissions"] = args.limite_submissoes
    if create:
        # ``LegacyExercise.type`` is required by the model serializer; the web
        # form defaults to automatic correction (0).
        changes.setdefault("type", 0)
        missing = [
            flag
            for flag, value in (
                ("--titulo", args.titulo),
                ("--abertura", args.abertura),
                ("--prazo", args.prazo),
                ("--formatos", args.formatos),
            )
            if value is None
        ]
        if missing:
            raise InvalidInput(
                "Informe " + ", ".join(missing) + " para criar o exercício."
            )
    elif not changes:
        raise InvalidInput("Informe ao menos um campo para editar o exercício.")
    return changes


# --------------------------------------------------------------- command runs


def run_whoami(client: ApiClient, args: argparse.Namespace) -> int:
    payload = resources.profile(client)
    emit(
        payload,
        args.json,
        rows=[
            (str(payload.get("email")), str(payload.get("is_admin"))),
        ],
        headers=("email", "admin"),
    )
    return EXIT_OK


def run_turmas(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "listar":
        payload = resources.offerings(client)
        rows = [
            (
                item.get("id"),
                item.get("classroom") or "",
                item.get("year"),
                item.get("term"),
            )
            for item in payload
        ]
        emit(payload, args.json, rows=rows, headers=("id", "turma", "ano", "período"))
    elif args.action == "mostrar":
        payload = resources.offering(client, args.id)
        emit(payload, args.json)
    elif args.action == "participantes":
        if args.adicionar:
            if not args.email:
                raise InvalidInput("Informe --email para adicionar o participante.")
            payload = resources.add_enrollment(
                client, args.id, args.email, args.papel, args.banido
            )
            emit(
                payload,
                args.json,
                message=(
                    f"Participante {payload.get('email')} gravado na turma "
                    f"{args.id} como {role_label(payload.get('role'))}."
                ),
            )
        else:
            payload = resources.enrollments(client, args.id)
            rows = [
                (
                    item.get("email"),
                    role_label(item.get("role")),
                    "sim" if item.get("banned") else "não",
                )
                for item in payload
            ]
            emit(
                payload,
                args.json,
                rows=rows,
                headers=("email", "papel", "banido"),
            )
    elif args.action == "email":
        if args.outbox:
            payload = resources.offering_mail(client, args.id)
            items = payload.get("items") or []
            rows = [
                (
                    item.get("id"),
                    item.get("subject"),
                    item.get("status"),
                    len(item.get("recipients") or []),
                    item.get("created_at"),
                    item.get("error") or "",
                )
                for item in items
            ]
            if not args.json:
                print(
                    "SMTP configurado: "
                    + ("sim" if payload.get("smtp_configured") else "não")
                    + " · backend: "
                    + str(payload.get("delivery_backend") or "nenhum")
                )
            emit(
                payload,
                args.json,
                rows=rows,
                headers=("id", "assunto", "situação", "destinos", "criado", "erro"),
            )
        else:
            if args.assunto is None or args.mensagem is None:
                raise InvalidInput(
                    "Informe --assunto e --mensagem para enviar, ou --outbox "
                    "para consultar o histórico."
                )
            payload = resources.send_offering_mail(
                client, args.id, args.assunto, args.mensagem
            )
            emit(
                payload,
                args.json,
                message=payload.get("detail")
                or f"Mensagem registrada no outbox da turma {args.id}.",
            )
    elif args.action == "config":
        changes = {
            "year": args.ano,
            "term": args.periodo,
            "classroom": args.sala,
            "end_date": args.fim,
            "visible_to_enroll": args.inscricoes_abertas,
            "enrollment_code": args.codigo,
        }
        changes = {key: value for key, value in changes.items() if value is not None}
        if changes:
            payload = resources.update_offering(client, args.id, changes)
            emit(
                payload,
                args.json,
                message=f"Configuração da turma {args.id} atualizada.",
            )
        else:
            payload = resources.offering(client, args.id)
            emit(payload, args.json)
    elif args.action == "rotacionar-codigo":
        payload = resources.rotate_enrollment_code(
            client, args.id, open_enroll=args.abrir
        )
        emit(
            payload,
            args.json,
            message=(
                f"Novo código de matrícula da turma {args.id}: "
                f"{payload.get('enrollment_code')}."
            ),
        )
    elif args.action == "notas-csv":
        downloaded = resources.export_offering_grades(client, args.id, args.out)
        emit_download(downloaded, args.json)
    elif args.action == "participantes-lote":
        emails = [e.strip() for e in args.emails.replace(";", ",").split(",") if e.strip()]
        if not emails:
            raise InvalidInput("Informe ao menos um e-mail em --emails.")
        items = [{"email": email, "action": args.operacao, "role": args.papel} for email in emails]
        payload = resources.bulk_enrollments(client, args.id, items)
        emit(
            payload,
            args.json,
            message=(
                f"Lote concluído: {len(payload.get('applied') or [])} aplicado(s), "
                f"{len(payload.get('errors') or [])} erro(s)."
            ),
        )
    return EXIT_OK


def run_exercicios(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "listar":
        payload = (
            resources.archived_exercises(client, args.turma)
            if args.arquivados
            else resources.exercises(client, args.turma)
        )
        rows = [
            (item.get("id"), item.get("title"), item.get("deadline", ""))
            for item in payload
        ]
        emit(payload, args.json, rows=rows, headers=("id", "título", "prazo"))
    elif args.action == "mostrar":
        if args.config:
            payload = resources.exercise_config(client, args.id)
            emit(payload, args.json)
        else:
            payload = resources.exercise(client, args.id)
            fields = (
                "id",
                "offering_id",
                "title",
                "open_date",
                "deadline",
                "max_submissions",
                "type",
                "can_view_results",
                "can_edit",
                "markdown",
                "description",
            )
            emit(
                payload,
                args.json,
                rows=[(field, text_value(payload.get(field))) for field in fields],
                headers=("campo", "valor"),
            )
    elif args.action == "criar":
        payload = resources.create_exercise(
            client, args.turma, exercise_changes(args, create=True)
        )
        emit(
            payload,
            args.json,
            message=f"Exercício {payload.get('id')} criado na turma {args.turma}.",
        )
    elif args.action == "editar":
        payload = resources.update_exercise(
            client, args.id, exercise_changes(args, create=False)
        )
        emit(
            payload,
            args.json,
            message=f"Exercício {args.id} atualizado.",
        )
    elif args.action in ("arquivar", "restaurar"):
        archived = args.action == "arquivar"
        payload = resources.archive_exercise(client, args.id, archived)
        emit(
            payload,
            args.json,
            message=(
                f"Exercício {args.id} arquivado."
                if archived
                else f"Exercício {args.id} restaurado."
            ),
        )
    elif args.action == "copiar":
        payload = resources.copy_exercise(
            client,
            args.turma,
            args.origem,
            args.abertura,
            args.prazo,
            args.mostrar_antes,
        )
        emit(
            payload,
            args.json,
            message=f"Exercício {payload.get('id')} copiado para a turma {args.turma}.",
        )
    elif args.action == "fontes":
        payload = resources.exercise_sources(client, args.turma, args.busca)
        rows = [
            (item.get("id"), item.get("title"), item.get("offering_id"))
            for item in payload
        ]
        emit(payload, args.json, rows=rows, headers=("id", "título", "turma"))
    elif args.action == "formatos":
        payload = resources.offering_formats(client, args.turma)
        rows = [
            (item.get("id"), item.get("name"), item.get("extension"))
            for item in payload
        ]
        emit(payload, args.json, rows=rows, headers=("id", "nome", "extensão"))
    return EXIT_OK


def run_casos(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "listar":
        payload = resources.cases(client, args.exercicio)
        rows = [
            (
                item.get("id"),
                item.get("cputime"),
                item.get("weight", 1),
                item.get("output_type"),
                "sim" if item.get("show_input") else "não",
                "sim" if item.get("show_expected_output") else "não",
                text_value(item.get("abs_error")),
            )
            for item in payload
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=(
                "id",
                "tempo",
                "peso",
                "saída",
                "entrada",
                "saída esperada",
                "tolerância",
            ),
        )
    elif args.action == "criar":
        changes = collect_case_changes(args)
        if not any(key in changes for key in ("input", "input_base64")):
            raise InvalidInput("Informe --entrada ou --entrada-file.")
        if not any(key in changes for key in ("output", "output_base64")):
            raise InvalidInput("Informe --saida ou --saida-file.")
        payload = resources.create_cases(client, args.exercicio, [changes])
        ids = payload.get("ids") if isinstance(payload, dict) else None
        emit(
            payload,
            args.json,
            message=f"Casos criados: {', '.join(str(item) for item in ids or [])}.",
        )
    elif args.action == "editar":
        payload = resources.update_case(
            client, args.exercicio, args.caso, collect_case_changes(args)
        )
        emit(
            payload,
            args.json,
            message=f"Caso {args.caso} do exercício {args.exercicio} atualizado.",
        )
    elif args.action == "remover":
        resources.delete_case(client, args.exercicio, args.caso)
        emit(
            None,
            args.json,
            message=f"Caso {args.caso} do exercício {args.exercicio} removido.",
        )
    elif args.action == "importar":
        path = Path(args.file).expanduser() if args.file else None
        if args.texto is None and path and path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(path) as archive:
                    members = [info for info in archive.infolist() if not info.is_dir()]
            except (OSError, zipfile.BadZipFile) as error:
                raise InvalidInput(f"Não foi possível ler o ZIP {path}: {error}") from error
            if len(members) == 1 and members[0].filename.lower().endswith(".csv"):
                name, content = import_payload(args)
                payload = resources.import_cases(client, args.exercicio, name, content)
                emit(
                    payload,
                    args.json,
                    message=(
                        f"Importação de casos enviada (job {payload.get('id')}, "
                        f"situação {payload.get('status')})."
                    ),
                )
                return EXIT_OK
            entries = cases_from_zip(path)
            created_ids: list[Any] = []
            batch: list[dict[str, Any]] = []
            batch_size = 0
            for case, size in entries:
                if batch and (len(batch) >= 25 or batch_size + size > MAX_CASE_BYTES):
                    response = resources.create_cases(client, args.exercicio, batch)
                    created_ids.extend(response.get("ids", []) if isinstance(response, dict) else [])
                    batch, batch_size = [], 0
                batch.append(case)
                batch_size += size
            if batch:
                response = resources.create_cases(client, args.exercicio, batch)
                created_ids.extend(response.get("ids", []) if isinstance(response, dict) else [])
            payload = {"ids": created_ids}
            emit(
                payload,
                args.json,
                message=f"Casos criados: {', '.join(str(item) for item in created_ids)}.",
            )
            return EXIT_OK
        name, content = import_payload(args)
        payload = resources.import_cases(client, args.exercicio, name, content)
        emit(
            payload,
            args.json,
            message=(
                f"Importação de casos enviada (job {payload.get('id')}, "
                f"situação {payload.get('status')})."
            ),
        )
    return EXIT_OK


def submission_rows(payload: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return [
        (
            item.get("id"),
            item.get("user_email_id", ""),
            status_label(item.get("status")),
            value_or_blank(item.get("score")),
            item.get("commit_time", ""),
        )
        for item in payload
    ]


def run_submissoes(client: ApiClient, args: argparse.Namespace) -> int:
    action = args.action
    if action == "listar":
        payload = resources.submissions(client, args.exercicio, args.equipe)
        emit(
            payload,
            args.json,
            rows=submission_rows(payload),
            headers=("id", "aluno", "situação", "nota", "horário"),
        )
    elif action == "mostrar":
        payload = resources.submission(client, args.id)
        execution = payload.get("execution") or {}
        fields = (
            "id",
            "exercise_id",
            "status",
            "score",
            "corrects",
            "commit_time",
            "diagnostic",
        )
        rows = [(field, text_value(payload.get(field))) for field in fields]
        rows.append(("situação", status_label(payload.get("status"))))
        rows.append(("executor", text_value(execution.get("executor"))))
        rows.append(("runtime", text_value(execution.get("runtime"))))
        emit(payload, args.json, rows=rows, headers=("campo", "valor"))
    elif action == "casos":
        payload = resources.submission_cases(client, args.id)
        rows = [
            (
                item.get("exercise_case_id"),
                item.get("status"),
                item.get("diagnostic") or "",
                text_value(item.get("cputime")),
                text_value(item.get("memused")),
            )
            for item in payload
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=("caso", "situação", "diagnóstico", "tempo", "memória"),
        )
    elif action == "reprocessar":
        payload = resources.requeue_submission(client, args.id)
        emit(
            payload,
            args.json,
            message=(
                f"Entrega {args.id} reenfileirada "
                f"(situação {status_label(payload.get('status'))})."
            ),
        )
    elif action == "reprocessar-todas":
        payload = resources.requeue_all(client, args.exercicio)
        emit(
            payload,
            args.json,
            message=(
                f"Reprocessamento em lote criado (job {payload.get('id')}, "
                f"situação {payload.get('status')})."
            ),
        )
    elif action == "nota":
        graded = resources.grade_submission(client, args.id, args.nota)
        comment = None
        if args.razao:
            comment = resources.comment_submission(client, args.id, args.razao)
        if comment is not None:
            payload = {"entrega": graded, "comentario": comment}
            emit(
                payload,
                args.json,
                message=(
                    f"Nota {graded.get('score')} atribuída à entrega {args.id}; "
                    "justificativa registrada como comentário."
                ),
            )
        else:
            emit(
                graded,
                args.json,
                message=f"Nota {graded.get('score')} atribuída à entrega {args.id}.",
            )
    elif action == "comentarios":
        payload = resources.submission_comments(client, args.id)
        rows = [
            (item.get("id"), item.get("author_email"), item.get("created_at"), item.get("text"))
            for item in payload
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=("id", "autor", "criado", "texto"),
        )
    elif action == "comentar":
        payload = resources.comment_submission(client, args.id, args.texto)
        emit(
            payload,
            args.json,
            message=f"Comentário {payload.get('id')} registrado na entrega {args.id}.",
        )
    return EXIT_OK


def run_entrega(client: ApiClient, args: argparse.Namespace) -> int:
    args.action = "mostrar"
    return run_submissoes(client, args)


def run_referencia(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "listar":
        payload = resources.reference_runs(client, args.exercicio)
        rows = [
            (
                item.get("id"),
                item.get("status"),
                item.get("filename"),
                item.get("correct_cases"),
                item.get("total_cases"),
                item.get("score"),
            )
            for item in payload
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=("id", "situação", "arquivo", "acertos", "casos", "nota"),
        )
        return EXIT_OK
    if args.action == "mostrar":
        payload = resources.reference_run(client, args.exercicio, args.execucao)
        emit(payload, args.json)
        return EXIT_OK
    if args.action == "cancelar":
        payload = resources.cancel_reference_run(
            client, args.exercicio, args.execucao
        )
        emit(
            payload,
            args.json,
            message=f"Cancelamento solicitado para a execução {args.execucao}.",
        )
        return EXIT_OK

    name, content = read_bytes(args.file, "arquivo da referência")
    preflight = resources.reference_preflight(client, args.exercicio, name, content)
    total = preflight.get("total_cases") if isinstance(preflight, dict) else 0
    if not total:
        raise InvalidInput(
            "O exercício não tem casos de teste; adicione casos antes de "
            "validar a referência."
        )
    issues = preflight.get("issues") or []
    if issues and not args.json:
        print(
            f"Aviso: a pré-validação encontrou {len(issues)} problema(s) nos casos.",
            file=sys.stderr,
        )
        for issue in issues:
            print(
                f"  caso {issue.get('case_id')}: {issue.get('message')}",
                file=sys.stderr,
            )
    run = resources.create_reference_run(client, args.exercicio, name, content)
    run_id = run.get("id") if isinstance(run, dict) else None
    if run_id is None:
        raise ApiError(0, "A API não devolveu o ID da execução de referência.")
    if args.sem_esperar:
        emit(run, args.json)
        return EXIT_OK
    final = resources.wait_reference(
        client,
        args.exercicio,
        int(run_id),
        timeout=args.tempo_limite,
        interval=args.intervalo,
    )
    status = final.get("status")
    payload = {"preflight": preflight, "execucao": final}
    emit(payload, args.json, message=f"Execução {run_id}: {status}.")
    if status != "succeeded":
        detail = final.get("error") or "a referência não passou em todos os casos."
        print(
            f"Referência {run_id} terminou como {status}: {detail}",
            file=sys.stderr,
        )
        return EXIT_API
    return EXIT_OK


def run_exportar(client: ApiClient, args: argparse.Namespace) -> int:
    out = require_out(args.out, "exportar")
    if args.action == "notas":
        downloaded = resources.results_csv(client, args.exercicio, out)
    else:
        downloaded = resources.submissions_zip(client, args.exercicio, out)
    emit_download(downloaded, args.json)
    return EXIT_OK


def run_listas(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "listar":
        payload = resources.exercise_lists(client, args.turma)
        rows = [
            (
                item.get("id"),
                item.get("title"),
                item.get("state"),
                item.get("revision"),
                item.get("item_count"),
                item.get("open_date"),
                item.get("deadline"),
            )
            for item in payload
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=("id", "título", "situação", "revisão", "itens", "abertura", "prazo"),
        )
    elif args.action == "mostrar":
        payload = resources.exercise_list(client, args.id)
        if args.json:
            emit(payload, args.json)
        else:
            summary = {
                key: payload.get(key)
                for key in (
                    "id",
                    "offering_id",
                    "title",
                    "state",
                    "revision",
                    "open_date",
                    "deadline",
                )
            }
            summary["description"] = payload.get("description")
            print_pairs({key: text_value(value) for key, value in summary.items()})
            items = payload.get("items") or []
            if items:
                print()
                print_table(
                    ("exercício", "título", "posição", "arquivado"),
                    [
                        (
                            item.get("exercise_id"),
                            item.get("title"),
                            item.get("position"),
                            "sim" if item.get("archived") else "não",
                        )
                        for item in items
                    ],
                )
    elif args.action == "criar":
        payload = resources.create_exercise_list(
            client,
            args.turma,
            {
                "title": args.titulo,
                "description": args.descricao,
                "open_date": args.abertura,
                "deadline": args.prazo,
            },
        )
        emit(
            payload,
            args.json,
            message=f"Lista {payload.get('id')} criada na turma {args.turma}.",
        )
    elif args.action == "editar":
        changes = {
            "title": args.titulo,
            "description": args.descricao,
            "open_date": args.abertura,
            "deadline": args.prazo,
            "expected_revision": args.revisao,
        }
        changes = {key: value for key, value in changes.items() if value is not None}
        payload = resources.update_exercise_list(client, args.id, changes)
        emit(
            payload,
            args.json,
            message=f"Lista {args.id} atualizada (revisão {payload.get('revision')}).",
        )
    elif args.action == "adicionar":
        if (args.exercicio is None) == (args.sequencia is None):
            raise InvalidInput(
                "Informe --exercicio para acrescentar um item ou --sequencia "
                "para substituir a ordem."
            )
        if args.exercicio is not None:
            payload = resources.add_exercise_list_item(
                client, args.id, args.exercicio, args.revisao
            )
            message = (
                f"Exercício {args.exercicio} adicionado à lista {args.id} "
                f"(revisão {payload.get('revision')})."
            )
        else:
            ids = resources.int_list(args.sequencia, "--sequencia")
            payload = resources.set_exercise_list_items(
                client, args.id, ids, args.revisao
            )
            message = (
                f"Lista {args.id} com a sequência {ids} "
                f"(revisão {payload.get('revision')})."
            )
        emit(payload, args.json, message=message)
    elif args.action == "publicar":
        payload = resources.publish_exercise_list(client, args.id, args.revisao)
        emit(
            payload,
            args.json,
            message=(
                f"Lista {args.id} publicada (revisão {payload.get('revision')}, "
                f"{payload.get('item_count')} item(ns))."
            ),
        )
    elif args.action == "preparar-publicacao":
        payload = resources.prepare_publish_plan(client, args.id, args.revisao)
        emit(
            payload,
            args.json,
            message=(
                f"Plano {payload.get('id')} criado para a lista {args.id}. "
                f"Aprove em: {payload.get('approval_url')}"
            ),
        )
    elif args.action == "remover":
        if args.exercicio is not None:
            resources.delete_exercise_list_item(
                client, args.id, args.exercicio, args.revisao
            )
            emit(
                None,
                args.json,
                message=(
                    f"Exercício {args.exercicio} removido da lista {args.id}."
                ),
            )
        else:
            resources.delete_exercise_list(client, args.id, args.revisao)
            emit(None, args.json, message=f"Lista {args.id} removida.")
    return EXIT_OK


def run_anexos(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "listar":
        payload = resources.auxiliary_files(client, args.exercicio)
        rows = [(item.get("id"), item.get("path")) for item in payload]
        emit(payload, args.json, rows=rows, headers=("id", "arquivo"))
    elif args.action == "enviar":
        name, content = read_bytes(args.file, "anexo")
        payload = resources.upload_auxiliary(client, args.exercicio, name, content)
        emit(
            payload,
            args.json,
            message=f"Anexo {payload.get('path')} enviado ao exercício {args.exercicio}.",
        )
    elif args.action == "baixar":
        out = require_out(args.out, "anexos baixar")
        downloaded = resources.download_auxiliary(
            client, args.exercicio, args.id, out
        )
        emit_download(downloaded, args.json)
    elif args.action == "remover":
        resources.delete_auxiliary(client, args.exercicio, args.id)
        emit(
            None,
            args.json,
            message=f"Anexo {args.id} removido do exercício {args.exercicio}.",
        )
    return EXIT_OK


def run_biblioteca(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "listar":
        payload = resources.library_exercises(
            client,
            search=args.busca,
            extensions=[item for item in (args.extensao or "").split(",") if item],
            offering=args.turma,
        )
        rows = [
            (
                item.get("id"),
                item.get("title"),
                (item.get("source_offering") or {}).get("course", ""),
                item.get("case_count"),
                "sim" if item.get("can_copy") else "não",
            )
            for item in payload
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=("id", "título", "turma de origem", "casos", "pode copiar"),
        )
    elif args.action == "copiar":
        payload = resources.copy_library_exercise(
            client,
            args.exercicio,
            args.turma,
            args.abertura,
            args.prazo,
            args.mostrar_antes,
        )
        emit(
            payload,
            args.json,
            message=(
                f"Exercício público {args.exercicio} copiado para a turma "
                f"{args.turma} como {payload.get('id')}."
            ),
        )
    elif args.action == "ofertas":
        payload = resources.library_offerings(client)
        rows = [
            (
                item.get("id"),
                item.get("course"),
                item.get("year"),
                item.get("term"),
                item.get("classroom"),
            )
            for item in payload
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=("id", "disciplina", "ano", "período", "turma"),
        )
    elif args.action == "formatos":
        payload = resources.library_formats(client)
        rows = [
            (item.get("id"), item.get("name"), item.get("extension"))
            for item in payload
        ]
        emit(payload, args.json, rows=rows, headers=("id", "nome", "extensão"))
    return EXIT_OK


def run_api(client: ApiClient, args: argparse.Namespace) -> int:
    data = build_args_json(args.data)
    files = build_args_files(args.file)
    if files and data is not None and not isinstance(data, dict):
        raise InvalidInput(
            "Com --file, use --data com um objeto JSON (campos do formulário)."
        )
    method = args.metodo.upper()
    if args.out:
        downloaded = client.download(
            args.caminho, args.out, method=method, data=data, files=files
        )
        emit_download(downloaded, args.json)
        return EXIT_OK
    payload = client.request(
        method, args.caminho, data=data, files=files
    )
    if isinstance(payload, (bytes, bytearray)):
        raise InvalidInput(
            "A resposta é binária; repita o comando com --out para salvar o arquivo."
        )
    emit(payload, args.json)
    return EXIT_OK


def run_tokens(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "listar":
        payload = resources.tokens(client)
        rows = [
            (
                item.get("id"),
                item.get("name"),
                item.get("prefix"),
                ",".join(item.get("scopes") or ()),
                "ativo" if item.get("active") else "inativo",
            )
            for item in payload
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=("id", "nome", "prefixo", "escopos", "estado"),
        )
    elif args.action == "criar":
        scopes = [s.strip() for s in args.escopos.split(",") if s.strip()] if args.escopos else None
        payload = resources.create_token(
            client, args.nome, scopes=scopes, expires_in_days=args.validade_dias
        )
        emit(
            payload,
            args.json,
            message=(
                f"Token #{payload.get('id')} criado (exibido uma única vez): "
                f"{payload.get('token')}"
            ),
        )
    elif args.action == "revogar":
        resources.revoke_token(client, args.id)
        emit({"id": args.id, "revogado": True}, args.json, message=f"Token {args.id} revogado.")
    return EXIT_OK


def run_planos(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "mostrar":
        payload = resources.action_plan(client, args.id)
        emit(payload, args.json)
    elif args.action == "aprovar":
        payload = resources.approve_action_plan(client, args.id)
        emit(payload, args.json, message=f"Plano {args.id} aprovado e executado.")
    return EXIT_OK


def run_login(args: argparse.Namespace) -> int:
    if getattr(args, "browser", False):
        from .browser_login import DEFAULT_BROWSER_SCOPES, run_browser_pkce_login

        scopes = tuple(
            s.strip() for s in (args.escopos or "").split(",") if s.strip()
        ) or DEFAULT_BROWSER_SCOPES
        payload = run_browser_pkce_login(
            args.url,
            label=args.rotulo or "runcodes CLI",
            scopes=scopes,
            open_browser=not args.sem_abrir,
            on_url=lambda url: print(f"Abra para autorizar a CLI: {url}", file=sys.stderr),
        )
        path = session_store.save(f"Bearer {payload['token']}", args.session_file_path)
        result = {
            "email": payload.get("email"),
            "token_id": payload.get("token_id"),
            "prefix": payload.get("prefix"),
            "scopes": payload.get("scopes"),
            "arquivo": str(path),
        }
        emit(
            result,
            args.json,
            message=(
                f"Token pessoal de {result['email']} salvo em {path} (modo 0600)."
            ),
        )
        return EXIT_OK
    try:
        email = args.email or input("E-mail: ").strip()
    except EOFError as error:
        raise InvalidInput(
            "Informe --email ou execute o login em um terminal interativo."
        ) from error
    if not email:
        raise InvalidInput("Informe o e-mail da conta.")
    try:
        password = getpass.getpass("Senha: ")
    except EOFError as error:
        raise InvalidInput("Senha não informada (entrada encerrada).") from error
    if not password:
        raise InvalidInput("Informe a senha.")
    client = ApiClient(args.url, "", timeout=args.timeout)
    client.login(email, password)
    path = session_store.save(client.session_cookie(), args.session_file_path)
    payload = {
        "email": email,
        "sessao_salva": True,
        "arquivo": str(path),
    }
    emit(
        payload,
        args.json,
        message=(
            f"Sessão de {email} salva em {path} (somente cookie, modo 0600)."
        ),
    )
    return EXIT_OK


def run_logout(args: argparse.Namespace) -> int:
    if not args.session:
        print(
            "Nenhuma sessão ativa encontrada em --session, RUNCODES_SESSION "
            f"ou {args.session_file_path}.",
            file=sys.stderr,
        )
        return EXIT_AUTH
    client = ApiClient(args.url, args.session, timeout=args.timeout)
    error: ApiError | None = None
    try:
        client.logout()
    except ApiError as failure:
        error = failure
    removed = session_store.clear(args.session_file_path)
    if error is not None:
        print(describe_error("logout", error), file=sys.stderr)
        print("O arquivo de sessão local foi removido mesmo assim.", file=sys.stderr)
        return error_code(error)
    payload = {"sessao_encerrada": True, "arquivo_removido": removed}
    emit(
        payload,
        args.json,
        message=(
            "Sessão encerrada na API."
            + (
                " Arquivo local removido."
                if removed
                else " Não havia arquivo local para remover."
            )
        ),
    )
    return EXIT_OK


# -------------------------------------------------------------------- dispatch


def run(client: ApiClient, args: argparse.Namespace) -> int:
    if args.command == "whoami":
        return run_whoami(client, args)
    if args.command == "turmas":
        return run_turmas(client, args)
    if args.command == "exercicios":
        return run_exercicios(client, args)
    if args.command == "casos":
        return run_casos(client, args)
    if args.command == "submissoes":
        return run_submissoes(client, args)
    if args.command == "entrega":
        return run_entrega(client, args)
    if args.command == "progresso":
        return run_progresso(client, args)
    if args.command == "referencia":
        return run_referencia(client, args)
    if args.command == "exportar":
        return run_exportar(client, args)
    if args.command == "listas":
        return run_listas(client, args)
    if args.command == "anexos":
        return run_anexos(client, args)
    if args.command == "biblioteca":
        return run_biblioteca(client, args)
    if args.command == "tokens":
        return run_tokens(client, args)
    if args.command == "planos":
        return run_planos(client, args)
    if args.command == "api":
        return run_api(client, args)
    raise SystemExit(EXIT_USAGE)


def print_scope(scope: dict[str, Any]) -> None:
    offering = scope.get("offering") or {}
    exercise = scope.get("exercise") or {}
    parts = [f"turma {offering.get('id', '?')}"]
    if exercise:
        parts.append(f"exercício {exercise.get('id')} ({exercise.get('title', '')})")
    parts.append(f"{scope.get('start', '?')} a {scope.get('end', '?')}")
    print(" · ".join(parts))


def progress_rows(payload: dict[str, Any]) -> list[tuple[str, str]]:
    totals = payload.get("totals") or {}
    fields = (
        ("entregas", "submissions"),
        ("alunas e alunos", "students"),
        ("corrigidas", "graded"),
        ("pendentes", "pending"),
        ("concluídas", "completed_students"),
        ("matriculados", "enrolled_students"),
        ("taxa de conclusão", "completion_rate"),
        ("média", "mean"),
        ("mediana", "median"),
        ("mínima", "min"),
        ("máxima", "max"),
    )
    return [(label, value_or_blank(totals.get(key))) for label, key in fields]


def print_progress(payload: dict[str, Any], exercise_filtered: bool) -> None:
    print_scope(payload.get("scope") or {})
    print_table(("métrica", "valor"), progress_rows(payload))
    if exercise_filtered:
        return
    rows = [
        (
            item.get("id", ""),
            item.get("title", ""),
            value_or_blank(item.get("submissions")),
            value_or_blank(item.get("students")),
            value_or_blank(item.get("completed_students")),
            value_or_blank(item.get("mean")),
        )
        for item in payload.get("by_exercise") or []
    ]
    if not rows:
        return
    print()
    print_table(
        ("exercício", "título", "entregas", "alunas/os", "concluídas", "média"), rows
    )


def run_progresso(client: ApiClient, args: argparse.Namespace) -> int:
    if args.action == "meu":
        payload = resources.offering_progress(client, args.turma)
        rows = [
            (
                item.get("exercise_id"),
                item.get("title"),
                item.get("attempts"),
                value_or_blank(item.get("best_score")),
                item.get("status"),
            )
            for item in (payload.get("exercises") or [])
        ]
        emit(
            payload,
            args.json,
            rows=rows,
            headers=("exercício", "título", "envios", "melhor nota", "situação"),
        )
        return EXIT_OK
    payload = resources.progress(client, args.turma, args.exercicio)
    if args.json:
        emit(payload, True)
    else:
        print_progress(payload, args.exercicio is not None)
    return EXIT_OK


# ---------------------------------------------------------------------- parser


def add_json(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Saída JSON",
    )


def add_exercise_fields(
    parser: argparse.ArgumentParser, *, create: bool
) -> None:
    required = create
    parser.add_argument("--titulo", required=required, help="Título do exercício")
    parser.add_argument("--descricao", default=None, help="Descrição")
    parser.add_argument(
        "--tipo",
        type=int,
        choices=(0, 1),
        default=None,
        help="0 = correção automática; 1 = avaliação manual",
    )
    parser.add_argument(
        "--abertura",
        required=required,
        help="Data de abertura (ISO 8601 ou datetime-local)",
    )
    parser.add_argument(
        "--prazo", required=required, help="Prazo (ISO 8601 ou datetime-local)"
    )
    parser.add_argument(
        "--formatos",
        required=required,
        default=None,
        help="IDs dos formatos permitidos, separados por vírgula (ex.: 1,3)",
    )
    parser.add_argument(
        "--mostrar-antes",
        action=argparse.BooleanOptionalAction,
        default=None,
        dest="mostrar_antes",
        help="Mostrar o enunciado antes da abertura",
    )
    parser.add_argument(
        "--markdown",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Interpretar a descrição como Markdown",
    )
    parser.add_argument(
        "--publico",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Publicar na biblioteca",
    )
    parser.add_argument(
        "--limite-submissoes",
        type=int,
        default=None,
        dest="limite_submissoes",
        help="Limite máximo de submissões por aluno (1 a 1000)",
    )
    parser.add_argument(
        "--sem-limite-submissoes",
        action="store_true",
        default=False,
        dest="sem_limite_submissoes",
        help="Remove o limite de submissões por aluno",
    )
    add_json(parser)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="runcodes",
        description=(
            "Cliente da API do run.codes para professoras e professores. "
            "As operações de escrita exigem vínculo de professor na turma ou "
            "conta administradora; a API decide e autoriza cada chamada."
        ),
    )
    parser.add_argument("--url", default=None, help="URL base da API")
    parser.add_argument(
        "--session",
        default=None,
        help="Cookie de sessão (sessionid=...; sobrepõe RUNCODES_SESSION)",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Token pessoal Bearer (rc_...; sobrepõe RUNCODES_TOKEN)",
    )
    parser.add_argument(
        "--session-file",
        default=None,
        help="Arquivo da sessão (padrão: ~/.config/runcodes/session)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Tempo limite HTTP em segundos (padrão: 30)",
    )
    parser.add_argument("--json", action="store_true", help="Saída JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    whoami = sub.add_parser("whoami", help="Mostra a conta autenticada e os escopos")
    add_json(whoami)

    login = sub.add_parser(
        "login", help="Entra com e-mail/senha ou navegador (--browser com PKCE)"
    )
    login.add_argument("--email", default=None, help="E-mail da conta")
    login.add_argument(
        "--browser",
        action="store_true",
        help="Autentica no navegador com Authorization Code + PKCE e salva token revogável",
    )
    login.add_argument(
        "--escopos",
        default=None,
        help="Escopos separados por vírgula para --browser (padrão: read,drafts:write,validate)",
    )
    login.add_argument(
        "--rotulo",
        default=None,
        help="Nome do token criado por --browser",
    )
    login.add_argument(
        "--sem-abrir",
        action="store_true",
        help="Mostra a URL sem tentar abrir o navegador automaticamente",
    )
    add_json(login)

    tokens_cmd = sub.add_parser("tokens", help="Tokens pessoais revogáveis (Bearer)")
    tokens_sub = tokens_cmd.add_subparsers(dest="action", required=True)
    tk_listar = tokens_sub.add_parser("listar", help="Lista seus tokens pessoais")
    add_json(tk_listar)
    tk_criar = tokens_sub.add_parser("criar", help="Cria um novo token pessoal")
    tk_criar.add_argument("--nome", required=True, help="Nome identificador do token")
    tk_criar.add_argument(
        "--escopos",
        default=None,
        help="Escopos separados por vírgula (read,drafts:write,validate,publish)",
    )
    tk_criar.add_argument(
        "--validade-dias",
        type=int,
        default=None,
        help="Validade em dias (1 a 365, padrão 90)",
    )
    add_json(tk_criar)
    tk_revogar = tokens_sub.add_parser("revogar", help="Revoga um token pessoal")
    tk_revogar.add_argument("--id", type=int, required=True, help="ID do token")
    add_json(tk_revogar)

    planos_cmd = sub.add_parser("planos", help="Planos de aprovação de ações de impacto")
    planos_sub = planos_cmd.add_subparsers(dest="action", required=True)
    pl_mostrar = planos_sub.add_parser("mostrar", help="Consulta um plano pelo UUID")
    pl_mostrar.add_argument("--id", required=True, help="UUID do plano")
    add_json(pl_mostrar)
    pl_aprovar = planos_sub.add_parser("aprovar", help="Aprova e executa um plano")
    pl_aprovar.add_argument("--id", required=True, help="UUID do plano")
    add_json(pl_aprovar)

    logout = sub.add_parser("logout", help="Encerra a sessão e remove o arquivo local")
    add_json(logout)

    # turmas ---------------------------------------------------------------
    turmas = sub.add_parser("turmas", help="Turmas")
    turmas_sub = turmas.add_subparsers(dest="action", required=True)
    turmas_listar = turmas_sub.add_parser("listar", help="Lista as turmas autorizadas")
    add_json(turmas_listar)
    turmas_mostrar = turmas_sub.add_parser(
        "mostrar", help="Mostra a configuração da turma"
    )
    turmas_mostrar.add_argument("--id", type=int, required=True, help="ID da turma")
    add_json(turmas_mostrar)
    turmas_participantes = turmas_sub.add_parser(
        "participantes", help="Lista ou adiciona participantes"
    )
    turmas_participantes.add_argument("--id", type=int, required=True, help="ID da turma")
    turmas_participantes.add_argument(
        "--adicionar", action="store_true", help="Adiciona/atualiza um participante"
    )
    turmas_participantes.add_argument("--email", default=None, help="E-mail do participante")
    turmas_participantes.add_argument(
        "--papel",
        type=int,
        choices=(0, 1, 2),
        default=0,
        help="0 = aluno, 1 = monitor, 2 = professor (padrão: 0)",
    )
    turmas_participantes.add_argument(
        "--banido", action="store_true", help="Marca o participante como banido"
    )
    add_json(turmas_participantes)
    turmas_email = turmas_sub.add_parser(
        "email", help="Envia mensagem à turma ou consulta o outbox"
    )
    turmas_email.add_argument("--id", type=int, required=True, help="ID da turma")
    turmas_email.add_argument("--assunto", default=None, help="Assunto da mensagem")
    turmas_email.add_argument("--mensagem", default=None, help="Corpo da mensagem")
    turmas_email.add_argument(
        "--outbox", action="store_true", help="Consulta o histórico em vez de enviar"
    )
    add_json(turmas_email)
    turmas_config = turmas_sub.add_parser(
        "config", help="Mostra ou altera a configuração da turma"
    )
    turmas_config.add_argument("--id", type=int, required=True, help="ID da turma")
    turmas_config.add_argument("--ano", type=int, default=None, help="Ano")
    turmas_config.add_argument("--periodo", type=int, default=None, help="Período")
    turmas_config.add_argument("--sala", default=None, help="Identificação da turma")
    turmas_config.add_argument(
        "--fim", default=None, help="Data final (ISO 8601 ou YYYY-MM-DD)"
    )
    turmas_config.add_argument(
        "--inscricoes-abertas",
        action=argparse.BooleanOptionalAction,
        default=None,
        dest="inscricoes_abertas",
        help="Permitir inscrição por código",
    )
    turmas_config.add_argument(
        "--codigo", default=None, help="Código de inscrição da turma"
    )
    add_json(turmas_config)
    turmas_rotacionar = turmas_sub.add_parser(
        "rotacionar-codigo", help="Gera novo código de matrícula único"
    )
    turmas_rotacionar.add_argument("--id", type=int, required=True, help="ID da turma")
    turmas_rotacionar.add_argument(
        "--abrir",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Abre ou fecha a matrícula por código ao rotacionar",
    )
    add_json(turmas_rotacionar)
    turmas_notas = turmas_sub.add_parser(
        "notas-csv", help="Baixa a planilha consolidada de notas da turma"
    )
    turmas_notas.add_argument("--id", type=int, required=True, help="ID da turma")
    turmas_notas.add_argument("--out", required=True, help="Arquivo/diretório de destino")
    add_json(turmas_notas)
    turmas_lote = turmas_sub.add_parser(
        "participantes-lote", help="Matricula, bloqueia ou remove vários participantes"
    )
    turmas_lote.add_argument("--id", type=int, required=True, help="ID da turma")
    turmas_lote.add_argument("--emails", required=True, help="E-mails separados por vírgula")
    turmas_lote.add_argument(
        "--operacao",
        choices=("enroll", "ban", "unban", "remove"),
        default="enroll",
        help="Operação a aplicar em todos os e-mails",
    )
    turmas_lote.add_argument("--papel", type=int, choices=(0, 1, 2), default=0)
    add_json(turmas_lote)

    # exercicios -----------------------------------------------------------
    exercicios = sub.add_parser("exercicios", help="Exercícios")
    exercicios_sub = exercicios.add_subparsers(dest="action", required=True)
    ex_listar = exercicios_sub.add_parser("listar", help="Lista os exercícios da turma")
    ex_listar.add_argument("--turma", type=int, required=True)
    ex_listar.add_argument(
        "--arquivados", action="store_true", help="Lista os arquivados"
    )
    add_json(ex_listar)
    ex_mostrar = exercicios_sub.add_parser("mostrar", help="Mostra o exercício")
    ex_mostrar.add_argument("--id", type=int, required=True, help="ID do exercício")
    ex_mostrar.add_argument(
        "--config", action="store_true", help="Mostra a configuração editável"
    )
    add_json(ex_mostrar)
    ex_criar = exercicios_sub.add_parser("criar", help="Cria um exercício")
    ex_criar.add_argument("--turma", type=int, required=True)
    add_exercise_fields(ex_criar, create=True)
    ex_editar = exercicios_sub.add_parser("editar", help="Edita um exercício")
    ex_editar.add_argument("--id", type=int, required=True)
    add_exercise_fields(ex_editar, create=False)
    ex_arquivar = exercicios_sub.add_parser("arquivar", help="Arquiva um exercício")
    ex_arquivar.add_argument("--id", type=int, required=True)
    add_json(ex_arquivar)
    ex_restaurar = exercicios_sub.add_parser("restaurar", help="Restaura um exercício")
    ex_restaurar.add_argument("--id", type=int, required=True)
    add_json(ex_restaurar)
    ex_copiar = exercicios_sub.add_parser(
        "copiar", help="Copia um exercício de outra turma ou da biblioteca"
    )
    ex_copiar.add_argument("--turma", type=int, required=True, help="Turma de destino")
    ex_copiar.add_argument("--origem", type=int, required=True, help="ID do exercício fonte")
    ex_copiar.add_argument("--abertura", required=True, help="Nova abertura")
    ex_copiar.add_argument("--prazo", required=True, help="Novo prazo")
    ex_copiar.add_argument(
        "--mostrar-antes",
        action=argparse.BooleanOptionalAction,
        default=None,
        dest="mostrar_antes",
        help="Mostrar o enunciado antes da abertura",
    )
    add_json(ex_copiar)
    ex_fontes = exercicios_sub.add_parser(
        "fontes", help="Lista exercícios disponíveis para copiar"
    )
    ex_fontes.add_argument("--turma", type=int, required=True)
    ex_fontes.add_argument("--busca", default=None, help="Filtro por título")
    add_json(ex_fontes)
    ex_formatos = exercicios_sub.add_parser(
        "formatos", help="Lista os formatos permitidos da turma"
    )
    ex_formatos.add_argument("--turma", type=int, required=True)
    add_json(ex_formatos)

    # casos ----------------------------------------------------------------
    casos = sub.add_parser("casos", help="Casos de teste")
    casos_sub = casos.add_subparsers(dest="action", required=True)
    casos_listar = casos_sub.add_parser("listar", help="Lista os casos do exercício")
    casos_listar.add_argument("--exercicio", type=int, required=True)
    add_json(casos_listar)
    casos_criar = casos_sub.add_parser("criar", help="Cria um caso de teste")
    casos_criar.add_argument("--exercicio", type=int, required=True)
    add_case_fields(casos_criar, partial=False)
    casos_editar = casos_sub.add_parser("editar", help="Edita um caso de teste")
    casos_editar.add_argument("--exercicio", type=int, required=True)
    casos_editar.add_argument("--caso", type=int, required=True)
    add_case_fields(casos_editar, partial=True)
    casos_remover = casos_sub.add_parser("remover", help="Remove um caso de teste")
    casos_remover.add_argument("--exercicio", type=int, required=True)
    casos_remover.add_argument("--caso", type=int, required=True)
    add_json(casos_remover)
    casos_importar = casos_sub.add_parser(
        "importar", help="Importa casos de CSV ou ZIP com stdin/arquivos"
    )
    casos_importar.add_argument("--exercicio", type=int, required=True)
    casos_importar.add_argument("--file", default=None, help="CSV/TXT, ZIP de casos ou ZIP com CSV")
    casos_importar.add_argument("--texto", default=None, help="CSV inline")
    add_json(casos_importar)

    # submissoes -----------------------------------------------------------
    submissoes = sub.add_parser("submissoes", help="Entregas")
    submissoes_sub = submissoes.add_subparsers(dest="action", required=True)
    sub_listar = submissoes_sub.add_parser("listar", help="Lista as entregas")
    sub_listar.add_argument("--exercicio", type=int, required=True)
    sub_listar.add_argument(
        "--equipe", action="store_true", help="Visão da equipe da turma"
    )
    add_json(sub_listar)
    sub_mostrar = submissoes_sub.add_parser("mostrar", help="Mostra a entrega")
    sub_mostrar.add_argument("--id", type=int, required=True, help="ID da entrega")
    add_json(sub_mostrar)
    sub_casos = submissoes_sub.add_parser("casos", help="Resultados por caso")
    sub_casos.add_argument("--id", type=int, required=True, help="ID da entrega")
    add_json(sub_casos)
    sub_reprocessar = submissoes_sub.add_parser(
        "reprocessar", help="Reenfileira uma entrega"
    )
    sub_reprocessar.add_argument("--id", type=int, required=True)
    add_json(sub_reprocessar)
    sub_reprocessar_todas = submissoes_sub.add_parser(
        "reprocessar-todas", help="Reenfileira todas as entregas do exercício"
    )
    sub_reprocessar_todas.add_argument("--exercicio", type=int, required=True)
    add_json(sub_reprocessar_todas)
    sub_nota = submissoes_sub.add_parser("nota", help="Atribui nota manual")
    sub_nota.add_argument("--id", type=int, required=True)
    sub_nota.add_argument("--nota", type=float, required=True, help="Nota de 0 a 10")
    sub_nota.add_argument(
        "--razao",
        "--motivo",
        default=None,
        dest="razao",
        help="Justificativa registrada como comentário da entrega",
    )
    add_json(sub_nota)
    sub_comentarios = submissoes_sub.add_parser(
        "comentarios", help="Lista comentários da entrega"
    )
    sub_comentarios.add_argument("--id", type=int, required=True)
    add_json(sub_comentarios)
    sub_comentar = submissoes_sub.add_parser(
        "comentar", help="Adiciona comentário à entrega"
    )
    sub_comentar.add_argument("--id", type=int, required=True)
    sub_comentar.add_argument("--texto", required=True)
    add_json(sub_comentar)

    entrega = sub.add_parser("entrega", help="Entrega individual")
    entrega_sub = entrega.add_subparsers(dest="action", required=True)
    entrega_mostrar = entrega_sub.add_parser("mostrar", help="Mostra o detalhe da entrega")
    entrega_mostrar.add_argument("--id", type=int, required=True, help="ID da entrega")
    add_json(entrega_mostrar)

    # progresso ------------------------------------------------------------
    progresso = sub.add_parser("progresso", help="Progresso e notas da turma")
    progresso_sub = progresso.add_subparsers(dest="action", required=True)
    consultar = progresso_sub.add_parser(
        "consultar",
        help="Consulta as estatísticas históricas da turma (professor ou administrador)",
    )
    consultar.add_argument("--turma", type=int, required=True, help="ID da turma")
    consultar.add_argument("--exercicio", type=int, default=None, help="ID do exercício")
    add_json(consultar)
    meu_prog = progresso_sub.add_parser(
        "meu",
        help="Consulta seu progresso (ou resumo da turma para docentes) via /progress",
    )
    meu_prog.add_argument("--turma", type=int, required=True, help="ID da turma")
    add_json(meu_prog)

    # referencia -----------------------------------------------------------
    referencia = sub.add_parser("referencia", help="Execução de referência")
    referencia_sub = referencia.add_subparsers(dest="action", required=True)
    ref_validar = referencia_sub.add_parser(
        "validar", help="Envia a referência e acompanha até succeeded/failed"
    )
    ref_validar.add_argument("--exercicio", type=int, required=True)
    ref_validar.add_argument("--file", required=True, help="Arquivo da solução de referência")
    ref_validar.add_argument(
        "--tempo-limite",
        type=float,
        default=120.0,
        help="Tempo máximo de espera em segundos (padrão: 120)",
    )
    ref_validar.add_argument(
        "--intervalo",
        type=float,
        default=2.0,
        help="Intervalo entre consultas em segundos (padrão: 2)",
    )
    ref_validar.add_argument(
        "--sem-esperar",
        action="store_true",
        help="Apenas envia e mostra a execução criada",
    )
    add_json(ref_validar)
    ref_listar = referencia_sub.add_parser("listar", help="Lista execuções recentes")
    ref_listar.add_argument("--exercicio", type=int, required=True)
    add_json(ref_listar)
    ref_mostrar = referencia_sub.add_parser("mostrar", help="Mostra uma execução")
    ref_mostrar.add_argument("--exercicio", type=int, required=True)
    ref_mostrar.add_argument("--execucao", type=int, required=True)
    add_json(ref_mostrar)
    ref_cancelar = referencia_sub.add_parser("cancelar", help="Cancela uma execução")
    ref_cancelar.add_argument("--exercicio", type=int, required=True)
    ref_cancelar.add_argument("--execucao", type=int, required=True)
    add_json(ref_cancelar)

    # exportar -------------------------------------------------------------
    exportar = sub.add_parser("exportar", help="Exportações do exercício")
    exportar_sub = exportar.add_subparsers(dest="action", required=True)
    for action, help_text in (
        ("notas", "Exporta as notas em CSV"),
        ("entregas", "Exporta as entregas em ZIP"),
    ):
        exporter = exportar_sub.add_parser(action, help=help_text)
        exporter.add_argument("--exercicio", type=int, required=True)
        exporter.add_argument("--out", required=True, help="Arquivo/diretório de destino")
        add_json(exporter)

    # listas ---------------------------------------------------------------
    listas = sub.add_parser("listas", help="Listas de exercícios")
    listas_sub = listas.add_subparsers(dest="action", required=True)
    ls_listar = listas_sub.add_parser("listar", help="Lista as listas da turma")
    ls_listar.add_argument("--turma", type=int, required=True)
    add_json(ls_listar)
    ls_mostrar = listas_sub.add_parser("mostrar", help="Mostra a lista")
    ls_mostrar.add_argument("--id", type=int, required=True)
    add_json(ls_mostrar)
    ls_criar = listas_sub.add_parser("criar", help="Cria uma lista em rascunho")
    ls_criar.add_argument("--turma", type=int, required=True)
    ls_criar.add_argument("--titulo", required=True)
    ls_criar.add_argument("--descricao", default=None)
    ls_criar.add_argument("--abertura", required=True)
    ls_criar.add_argument("--prazo", required=True)
    add_json(ls_criar)
    ls_editar = listas_sub.add_parser("editar", help="Edita uma lista em rascunho")
    ls_editar.add_argument("--id", type=int, required=True)
    ls_editar.add_argument("--titulo", default=None)
    ls_editar.add_argument("--descricao", default=None)
    ls_editar.add_argument("--abertura", default=None)
    ls_editar.add_argument("--prazo", default=None)
    ls_editar.add_argument("--revisao", type=int, default=None)
    add_json(ls_editar)
    ls_adicionar = listas_sub.add_parser(
        "adicionar", help="Adiciona um exercício ou substitui a sequência"
    )
    ls_adicionar.add_argument("--id", type=int, required=True)
    ls_adicionar.add_argument("--exercicio", type=int, default=None)
    ls_adicionar.add_argument(
        "--sequencia", default=None, help="IDs na ordem final, ex.: 7,8,9"
    )
    ls_adicionar.add_argument("--revisao", type=int, default=None)
    add_json(ls_adicionar)
    ls_publicar = listas_sub.add_parser("publicar", help="Publica a lista")
    ls_publicar.add_argument("--id", type=int, required=True)
    ls_publicar.add_argument("--revisao", type=int, default=None)
    add_json(ls_publicar)
    ls_prep = listas_sub.add_parser(
        "preparar-publicacao",
        help="Prepara um plano de publicação com link para aprovação na web",
    )
    ls_prep.add_argument("--id", type=int, required=True)
    ls_prep.add_argument("--revisao", type=int, default=None)
    add_json(ls_prep)
    ls_remover = listas_sub.add_parser(
        "remover", help="Remove a lista ou um item dela"
    )
    ls_remover.add_argument("--id", type=int, required=True)
    ls_remover.add_argument(
        "--exercicio", type=int, default=None, help="Remove apenas este item"
    )
    ls_remover.add_argument("--revisao", type=int, default=None)
    add_json(ls_remover)

    # anexos ---------------------------------------------------------------
    anexos = sub.add_parser("anexos", help="Arquivos auxiliares do exercício")
    anexos_sub = anexos.add_subparsers(dest="action", required=True)
    an_listar = anexos_sub.add_parser("listar", help="Lista os anexos")
    an_listar.add_argument("--exercicio", type=int, required=True)
    add_json(an_listar)
    an_enviar = anexos_sub.add_parser("enviar", help="Envia um anexo")
    an_enviar.add_argument("--exercicio", type=int, required=True)
    an_enviar.add_argument("--file", required=True, help="Arquivo local")
    add_json(an_enviar)
    an_baixar = anexos_sub.add_parser("baixar", help="Baixa um anexo")
    an_baixar.add_argument("--exercicio", type=int, required=True)
    an_baixar.add_argument("--id", type=int, required=True, help="ID do anexo")
    an_baixar.add_argument("--out", required=True, help="Arquivo/diretório de destino")
    add_json(an_baixar)
    an_remover = anexos_sub.add_parser("remover", help="Remove um anexo")
    an_remover.add_argument("--exercicio", type=int, required=True)
    an_remover.add_argument("--id", type=int, required=True, help="ID do anexo")
    add_json(an_remover)

    # biblioteca -----------------------------------------------------------
    biblioteca = sub.add_parser("biblioteca", help="Biblioteca pública de exercícios")
    biblioteca_sub = biblioteca.add_subparsers(dest="action", required=True)
    bib_listar = biblioteca_sub.add_parser("listar", help="Lista a biblioteca")
    bib_listar.add_argument("--busca", default=None, help="Título ou descrição")
    bib_listar.add_argument(
        "--extensao", default=None, help="Extensões separadas por vírgula (ex.: c,cpp)"
    )
    bib_listar.add_argument(
        "--turma", type=int, default=None, help="Filtra pela turma de origem"
    )
    add_json(bib_listar)
    bib_copiar = biblioteca_sub.add_parser(
        "copiar", help="Copia um exercício público para uma turma"
    )
    bib_copiar.add_argument("--exercicio", type=int, required=True)
    bib_copiar.add_argument("--turma", type=int, required=True)
    bib_copiar.add_argument("--abertura", required=True)
    bib_copiar.add_argument("--prazo", required=True)
    bib_copiar.add_argument(
        "--mostrar-antes",
        action=argparse.BooleanOptionalAction,
        default=None,
        dest="mostrar_antes",
    )
    add_json(bib_copiar)
    bib_ofertas = biblioteca_sub.add_parser(
        "ofertas", help="Turmas em que a conta pode copiar"
    )
    add_json(bib_ofertas)
    bib_formatos = biblioteca_sub.add_parser(
        "formatos", help="Formatos disponíveis na biblioteca"
    )
    add_json(bib_formatos)

    # api ------------------------------------------------------------------
    api = sub.add_parser(
        "api",
        help="Chama qualquer rota /api/v1 (escape hatch para professor)",
    )
    api.add_argument(
        "metodo",
        type=str.upper,
        choices=("GET", "POST", "PUT", "PATCH", "DELETE"),
        help="GET, POST, PATCH, PUT ou DELETE",
    )
    api.add_argument("caminho", help="Caminho da rota, ex.: /offerings/3/exercises")
    api.add_argument("--data", default=None, help="Corpo JSON")
    api.add_argument(
        "--file",
        action="append",
        default=None,
        help="Campo=arquivo para multipart (repetível)",
    )
    api.add_argument("--out", default=None, help="Salva a resposta binária neste caminho")
    add_json(api)

    mcp_cmd = sub.add_parser(
        "mcp", help="Inicia o servidor MCP local em stdio ou Streamable HTTP (--http)"
    )
    mcp_cmd.add_argument(
        "--http",
        action="store_true",
        help="Expõe o servidor MCP por Streamable HTTP em POST /mcp",
    )
    mcp_cmd.add_argument(
        "--host",
        default="127.0.0.1",
        help="Endereço de escuta para --http (padrão: 127.0.0.1)",
    )
    mcp_cmd.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Porta TCP para --http (padrão: 8765)",
    )

    return parser


def add_case_fields(parser: argparse.ArgumentParser, *, partial: bool) -> None:
    parser.add_argument("--entrada", default=None, help="Entrada do caso (texto UTF-8)")
    parser.add_argument(
        "--entrada-file", default=None, help="Arquivo com a entrada do caso"
    )
    parser.add_argument("--saida", default=None, help="Saída esperada (texto UTF-8)")
    parser.add_argument(
        "--saida-file", default=None, help="Arquivo com a saída esperada"
    )
    parser.add_argument(
        "--segundos",
        type=int,
        default=None,
        help="Limite de CPU em segundos (1 a 30, padrão da API: 3)",
    )
    parser.add_argument(
        "--peso",
        type=int,
        default=None,
        help="Peso do caso na nota (0 a 100, padrão da API: 1)",
    )
    parser.add_argument(
        "--saida-tipo",
        type=int,
        choices=(1, 2, 3),
        default=None,
        help="1 = texto, 2 = numérica, 3 = binária",
    )
    parser.add_argument(
        "--erro-abs", type=float, default=None, help="Tolerância para saída numérica"
    )
    parser.add_argument(
        "--mostrar-entrada",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Exibir a entrada ao aluno",
    )
    parser.add_argument(
        "--mostrar-saida-esperada",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Exibir a saída esperada ao aluno",
    )
    parser.add_argument(
        "--mostrar-saida-usuario",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Exibir a saída do aluno",
    )
    add_json(parser)


# ---------------------------------------------------------------- error paths


def error_code(error: ApiError) -> int:
    if error.status in (401, 403):
        return EXIT_AUTH
    if error.status == 0:
        return EXIT_NETWORK
    return EXIT_API


def describe_error(command: str, error: ApiError) -> str:
    """Human message for the HTTP statuses the API uses for access decisions."""
    hint = COMMAND_HINTS.get(command)
    if command == "login":
        if "csrf" in str(error).lower():
            return (
                f"{str(error).strip()} Nenhuma sessão foi salva."
            )
        if error.status in (401, 403):
            return "E-mail ou senha inválidos. Nenhuma sessão foi salva."
        if error.status == 0:
            return str(error)
        return f"Erro da API ({error.status}) no login: {str(error).strip()}"
    if error.status == 401:
        message = (
            "Sessão inválida ou expirada. Atualize RUNCODES_SESSION ou use "
            "runcodes login."
        )
    elif error.status == 403:
        message = (
            "Acesso negado: a conta não tem permissão para este recurso. "
            "Operações de escrita exigem professor da turma ou administrador."
        )
    elif error.status == 404:
        message = "Não encontrado ou fora do seu acesso."
    elif error.status == 0:
        return str(error)
    else:
        detail = str(error).strip() or "sem detalhe"
        return f"Erro da API ({error.status}): {detail}"
    if hint and error.status in (403, 404):
        message = f"{message} {hint}"
    detail = str(error).strip()
    if detail and detail != message:
        message = f"{message} Detalhe: {detail}"
    return message


def resolve_session(
    args: argparse.Namespace,
) -> tuple[str, Path, str]:
    """Session precedence: --session > RUNCODES_SESSION > saved file."""
    session_file = session_store.resolve(args.session_file)
    env_session = os.environ.get("RUNCODES_SESSION", "")
    saved = ""
    if not args.session and not env_session:
        saved = session_store.load(session_file)
    session = args.session or env_session or saved
    if args.session:
        source = "--session"
    elif env_session:
        source = "RUNCODES_SESSION"
    elif saved:
        source = str(session_file)
    else:
        source = "nenhuma"
    return session, session_file, source


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    client_env = ApiClient.from_env()
    args.url = (args.url or client_env.base_url).rstrip("/")

    if args.command == "login":
        # Login must work even when a previous session file is unreadable; it
        # always starts from an empty cookie and writes a fresh file.
        args.session = ""
        try:
            args.session_file_path = session_store.resolve(args.session_file)
            return run_login(args)
        except ApiError as error:
            print(describe_error("login", error), file=sys.stderr)
            return error_code(error)
        except InvalidInput as error:
            print(str(error), file=sys.stderr)
            return EXIT_USAGE
        except session_store.SessionStoreError as error:
            print(str(error), file=sys.stderr)
            return EXIT_AUTH

    try:
        session, session_file, _source = resolve_session(args)
    except session_store.SessionStoreError as error:
        print(f"{error} Use --session ou RUNCODES_SESSION.", file=sys.stderr)
        return EXIT_AUTH
    args.session = session
    args.token = (args.token or os.environ.get("RUNCODES_TOKEN", "")).strip()
    args.session_file_path = session_file

    if args.command == "logout":
        try:
            return run_logout(args)
        except session_store.SessionStoreError as error:
            print(str(error), file=sys.stderr)
            return EXIT_AUTH

    if args.command == "mcp":
        if getattr(args, "http", False):
            from .mcp_http import serve_http

            return serve_http(
                base_url=args.url,
                session=args.session,
                token=args.token,
                host=args.host,
                port=args.port,
                timeout=args.timeout,
            )
        from .mcp import serve_stdio

        return serve_stdio(
            ApiClient(args.url, args.session, timeout=args.timeout, token=args.token)
        )

    client = ApiClient(args.url, args.session, timeout=args.timeout, token=args.token)
    if not client.has_auth:
        print(
            "Informe --token, RUNCODES_TOKEN, --session, RUNCODES_SESSION ou rode "
            "runcodes login antes de usar este comando.",
            file=sys.stderr,
        )
        return EXIT_AUTH
    try:
        return run(client, args)
    except InvalidInput as error:
        print(str(error), file=sys.stderr)
        return EXIT_USAGE
    except ReferenceTimeout as error:
        print(str(error), file=sys.stderr)
        print(
            "A execução continua no servidor; consulte com "
            f"runcodes referencia mostrar --exercicio {args.exercicio} "
            f"--execucao {error.run.get('id', '?')}.",
            file=sys.stderr,
        )
        return EXIT_TIMEOUT
    except ApiError as error:
        print(describe_error(args.command, error), file=sys.stderr)
        return error_code(error)


def entrypoint() -> None:
    raise SystemExit(main())


if __name__ == "__main__":
    entrypoint()
