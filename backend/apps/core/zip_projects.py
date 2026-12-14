"""Validate and describe ZIP project submissions before they are stored.

The grading engine applies the same wrapper-folder and entry-point rules when
it unpacks the archive (``rcc.engine.workspace``); keep the two in step.
"""

import posixpath
import re
import stat
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass

MIB = 1024 * 1024
# \u0300-\u036f keeps accents that macOS stores as base letter + combining mark.
SAFE_SOURCE_PATH = re.compile(r"[\w\u0300-\u036f.+\-/]+")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
HEADERS = {"h", "hpp"}
ENTRY_POINTS = ("main.py", "__main__.py")
MAKEFILES = {"Makefile", "makefile"}
# Profile language -> (source extensions, needs an entry point)
LANGUAGES = {
    "c": ({"c"}, False),
    "cpp": ({"cpp", "cc", "cxx", "c++"}, False),
    "py": ({"py"}, True),
}


class ZipRejected(ValueError):
    """The archive cannot be accepted; the message is shown to the student."""


@dataclass(frozen=True)
class ZipLimits:
    compressed: int = 5 * MIB
    expanded: int = 25 * MIB
    entries: int = 200
    depth: int = 8


@dataclass(frozen=True)
class ZipEntry:
    path: str
    size: int


@dataclass(frozen=True)
class ZipProject:
    language: str
    root: str
    files: list[ZipEntry]
    sources: list[str]


def ignored(name):
    return name.split("/")[0] == "__MACOSX" or posixpath.basename(name) == ".DS_Store"


def member_name(info):
    """Windows tools such as PowerShell 5.1 store ``\\`` as the separator, and
    macOS stores accents decomposed; the engine extracts the composed (NFC) form."""
    return unicodedata.normalize("NFC", info.filename.replace("\\", "/"))


def check_name(name):
    parts = name.rstrip("/").split("/")
    if (
        name.startswith("/")
        or re.match(r"[A-Za-z]:", name)
        or ".." in parts
        or "" in parts
        or CONTROL.search(name)
    ):
        raise ZipRejected(f"Caminho não permitido no ZIP: {name!r}")


def check_kind(info):
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise ZipRejected(f"O ZIP contém um link ou arquivo especial: {info.filename}")
    if info.flag_bits & 1:
        raise ZipRejected("O ZIP está protegido por senha.")


def detect_language(project):
    counts = {}
    for name in sorted(project):
        suffix = posixpath.splitext(name)[1][1:].lower()
        for language, (extensions, _) in LANGUAGES.items():
            if suffix in extensions:
                counts[language] = counts.get(language, 0) + 1
                break
    if not counts:
        raise ZipRejected(
            "O projeto não tem arquivos de código de uma linguagem aceita."
        )
    return max(counts, key=counts.__getitem__)


def select_sources(project, extension, entry_point, legacy_names):
    has_makefile = bool(MAKEFILES.intersection(project))
    if extension == "make":
        if not has_makefile:
            raise ZipRejected("O projeto precisa de um Makefile na raiz.")
        return []
    if has_makefile:
        raise ZipRejected("Use o perfil Makefile para enviar um projeto com Makefile.")
    if extension not in LANGUAGES:
        raise ZipRejected("A linguagem do perfil ZIP não está disponível.")
    extensions, interpreted = LANGUAGES[extension]
    sources = sorted(
        name
        for name in project
        if (suffix := posixpath.splitext(name)[1][1:].lower()) in extensions
        and suffix not in HEADERS
    )
    if not interpreted:
        chosen = sources
    elif entry_point is not None:
        if entry_point not in project:
            raise ZipRejected(f"O ponto de entrada {entry_point} não está no projeto.")
        chosen = [entry_point]
    else:
        root = [name for name in ENTRY_POINTS if name in sources]
        if root:
            chosen = root[:1]
        elif len(sources) == 1:
            chosen = sources
        else:
            raise ZipRejected("Defina o ponto de entrada do projeto.")
    if not chosen:
        raise ZipRejected("O projeto não tem arquivos de código para esta linguagem.")
    for name in chosen:
        if not SAFE_SOURCE_PATH.fullmatch(name):
            message = (
                f"O nome {name!r} tem caracteres não permitidos. "
                "Use letras, números, ponto, hífen, mais e sublinhado."
            )
            if name in legacy_names:
                message += " Recrie o ZIP com nomes em UTF-8 para preservar acentos."
            raise ZipRejected(message)
    return chosen


def inspect_zip(file, extension, entry_point=None, limits=ZipLimits()):
    file.seek(0, 2)
    if file.tell() > limits.compressed:
        raise ZipRejected(
            f"O ZIP compactado passa de {limits.compressed // MIB or 1} MB."
        )
    file.seek(0)
    try:
        with zipfile.ZipFile(file) as bundle:
            return describe(bundle, extension, entry_point, limits)
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError) as error:
        raise ZipRejected(
            "O arquivo não é um ZIP válido ou está corrompido."
        ) from error


def describe(bundle, extension, entry_point, limits):
    infos = bundle.infolist()
    seen = set()
    for info in infos:
        check_name(member_name(info))
        check_kind(info)
        name = member_name(info)
        depth = name.rstrip("/").count("/") + name.endswith("/")
        if depth > limits.depth:
            raise ZipRejected(f"O ZIP passa de {limits.depth} níveis de pastas.")
        key = name.casefold()
        if key in seen:
            raise ZipRejected(f"Nome duplicado no ZIP: {name}")
        seen.add(key)
    files = [
        i
        for i in infos
        if not member_name(i).endswith("/") and not ignored(member_name(i))
    ]
    if len(files) > limits.entries:
        raise ZipRejected(f"O ZIP passa de {limits.entries} arquivos.")

    total, sizes = 0, {}
    legacy_names = set()
    for info in files:
        size = 0
        with bundle.open(info) as source:
            while chunk := source.read(64 * 1024):
                size += len(chunk)
                total += len(chunk)
                if total > limits.expanded:
                    raise ZipRejected(
                        f"O projeto descompactado passa de {limits.expanded // MIB or 1} MB."
                    )
        name = member_name(info)
        sizes[name] = size
        # ZIPs without the UTF-8 flag use CP437. Old Windows tools may have
        # written another codepage without recording which one in the archive.
        if not info.flag_bits & 0x800 and not name.isascii():
            legacy_names.add(name)

    tops = {name.split("/")[0] for name in sizes if "/" in name}
    root = f"{tops.pop()}/" if len(tops) == 1 and all("/" in n for n in sizes) else ""
    project = {name.removeprefix(root): size for name, size in sizes.items()}
    if extension == "auto":
        extension = detect_language(project)
    return ZipProject(
        language=extension,
        root=root,
        files=[ZipEntry(path, project[path]) for path in sorted(project)],
        sources=select_sources(
            project,
            extension,
            entry_point,
            {name.removeprefix(root) for name in legacy_names},
        ),
    )
