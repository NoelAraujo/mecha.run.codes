"""Turn a teacher's lab folder into the stored CTest package and its groups."""

import io
import re
import stat
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from django.core.files.uploadedfile import SimpleUploadedFile

from .teaching_assets import (
    CTEST_FILE_SUFFIXES,
    CTEST_SUITE_FILENAME,
    MAX_CTEST_SUITE_BYTES,
    MAX_CTEST_SUITE_EXPANDED_BYTES,
    inspect_ctest_suite,
)

MAX_GROUPS = 25
MAX_RAW_ENTRIES = 2000
SOURCE_SUFFIXES = {".cpp", ".cc", ".cxx"}
# Student skeleton, teacher solution and build leftovers never reach the grader.
SKIPPED_FOLDERS = ("src", "old_cmake", "build", "__MACOSX")
COMMENT_OR_LITERAL = re.compile(
    r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""", re.DOTALL
)
TEST_MACRO = re.compile(
    r"^[ \t]*(?:TEST|TEST_F|TEST_P|TYPED_TEST|TYPED_TEST_P)\s*\(\s*"
    r"([A-Za-z_]\w*)\s*,\s*([A-Za-z_]\w*)\s*\)",
    re.MULTILINE,
)


DIRECTIVE = re.compile(r"^\s*#\s*(ifdef|ifndef|if|elif|else|endif|define)\b(.*)$")


@dataclass(frozen=True)
class SuitePackage:
    content: bytes
    groups: dict[str, int]
    ignored: list[str]


def _compiled_lines(code: str, defined: set[str]) -> str:
    """Drop blocks that ``#ifdef``/``#ifndef``/``#if 0`` leave out of the build.

    Other conditions cannot be evaluated here and are assumed to be compiled.
    """
    kept: list[str] = []
    stack: list[tuple[bool, bool]] = []  # (active, condition is known)
    local: set[str] = set()
    for line in code.splitlines():
        active = all(item[0] for item in stack)
        if match := DIRECTIVE.match(line):
            directive, argument = match.group(1), match.group(2).strip()
            name = argument.split()[0] if argument else ""
            if directive in ("ifdef", "ifndef"):
                # Names starting with "_" are usually compiler built-ins.
                present = name in defined | local or name.startswith("_")
                stack.append((present == (directive == "ifdef"), True))
            elif directive == "if":
                stack.append((argument != "0", argument == "0"))
            elif directive in ("else", "elif") and stack:
                was_active, known = stack[-1]
                stack[-1] = (not was_active if known else True, known)
            elif directive == "endif" and stack:
                stack.pop()
            elif directive == "define" and active:
                local.add(name.split("(")[0])
        elif active:
            kept.append(line)
    return "\n".join(kept)


def discover_groups(sources, cmake: str = "") -> dict[str, int]:
    """Count enabled tests per GoogleTest suite, in order of appearance."""
    # Any name the CMake project mentions may be passed as a definition.
    defined = set(re.findall(r"(?:-D|\b)([A-Za-z_]\w*)", re.sub(r"#[^\n]*", "", cmake)))
    groups: dict[str, int] = {}
    for source in sources:
        code = _compiled_lines(COMMENT_OR_LITERAL.sub(" ", source), defined)
        for suite, test in TEST_MACRO.findall(code):
            if not (suite.startswith("DISABLED_") or test.startswith("DISABLED_")):
                groups[suite] = groups.get(suite, 0) + 1
    return groups


def _kept(path: PurePosixPath) -> bool:
    if len(path.parts) > 1 and path.parts[0].startswith(SKIPPED_FOLDERS):
        return False
    if any(part.startswith(".") for part in path.parts):
        return False
    return path.name == "CMakeLists.txt" or (path.suffix.lower() in CTEST_FILE_SUFFIXES)


def _members(archive):
    """Return ``(relative path, info)`` pairs, without a single wrapper folder."""
    infos = [info for info in archive.infolist() if not info.is_dir()]
    if len(infos) > MAX_RAW_ENTRIES:
        raise ValueError("O pacote tem arquivos demais.")
    members = []
    for info in infos:
        name = unicodedata.normalize("NFC", info.filename)
        path = PurePosixPath(name)
        if (
            "\\" in name
            or path.is_absolute()
            or ".." in path.parts
            or stat.S_ISLNK(info.external_attr >> 16)
            or info.flag_bits & 0x1
        ):
            raise ValueError("O pacote contém um caminho ou arquivo inválido.")
        if path.parts and path.parts[0] != "__MACOSX":
            members.append((path, info))
    tops = {path.parts[0] for path, _ in members}
    if len(tops) == 1 and all(len(path.parts) > 1 for path, _ in members):
        members = [(path.relative_to(path.parts[0]), info) for path, info in members]
    return members


def prepare_package(upload) -> SuitePackage:
    """Validate an uploaded lab ZIP and keep only what grading needs."""
    if upload.size > MAX_CTEST_SUITE_BYTES:
        raise ValueError("O pacote excede o limite de 10 MB.")
    clean = io.BytesIO()
    sources, ignored, expanded, cmake = [], [], 0, []
    try:
        upload.seek(0)
        with (
            zipfile.ZipFile(upload) as archive,
            zipfile.ZipFile(clean, "w", zipfile.ZIP_DEFLATED) as stored,
        ):
            for path, info in _members(archive):
                if not _kept(path):
                    ignored.append(str(path))
                    continue
                with archive.open(info) as source:
                    content = source.read(MAX_CTEST_SUITE_EXPANDED_BYTES - expanded + 1)
                expanded += len(content)
                if expanded > MAX_CTEST_SUITE_EXPANDED_BYTES:
                    raise ValueError("O pacote descompactado excede 25 MB.")
                stored.writestr(str(path), content)
                if path.name == "CMakeLists.txt" or path.suffix == ".cmake":
                    cmake.append(content.decode("utf-8", errors="replace"))
                if path.suffix.lower() in SOURCE_SUFFIXES:
                    sources.append(content.decode("utf-8", errors="replace"))
    except (zipfile.BadZipFile, OSError, RuntimeError) as error:
        raise ValueError("Envie um arquivo ZIP válido.") from error
    inspect_ctest_suite(SimpleUploadedFile(CTEST_SUITE_FILENAME, clean.getvalue()))
    groups = discover_groups(sources, "\n".join(cmake))
    if not groups:
        raise ValueError("Nenhum teste GoogleTest (TEST, TEST_F…) foi encontrado.")
    if len(groups) > MAX_GROUPS:
        raise ValueError(f"O pacote tem mais de {MAX_GROUPS} grupos de teste.")
    if any(len(name) > 100 for name in groups):
        raise ValueError("Use nomes de grupo com até 100 caracteres.")
    return SuitePackage(clean.getvalue(), groups, sorted(ignored))
