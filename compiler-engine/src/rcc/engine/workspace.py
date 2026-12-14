"""Workspace management: download inputs, prepare files, store outputs."""

import asyncio
import json
import os
import posixpath
import re
import shutil
import stat
import unicodedata
import zipfile
from collections.abc import Iterable
from typing import TYPE_CHECKING, cast

from ..config import Config
from ..languages import (
    deduce_language,
    is_compilable,
    language_from_extension,
    standardize_extension,
)
from ..model import Commit, TestCase
from .common import ensure_directory, raise_first_error, set_extension
from .ctest_report import CTEST_GROUP_FILENAME, CTEST_SUITE_FILENAME
from .submission_policy import check_submission

if TYPE_CHECKING:
    from ..provider.data import DataProvider
    from ..provider.storage import StorageProvider


# \u0300-\u036f keeps accents macOS stores as base letter + combining mark.
SAFE_SOURCE_PATH = re.compile(r"[\w\u0300-\u036f.+\-/]+")
HEADER_EXTENSIONS = {"h", "hpp", "vh"}
INTERPRETER_ENTRY_POINTS = ("main.py", "__main__.py")
MAKEFILES = {"Makefile", "makefile"}
# Same ceilings the web service enforces before accepting the upload.
MAX_EXTRACTED_BYTES = 25 * 1024 * 1024
MAX_ENTRIES = 200


def project_members(names: Iterable[str]) -> list[str]:
    """Archive files that belong to the project (no folders or OS metadata)."""
    return [
        name
        for name in names
        if not name.endswith("/")
        and name.split("/")[0] != "__MACOSX"
        and posixpath.basename(name) != ".DS_Store"
    ]


def wrapper_prefix(members: list[str]) -> str:
    """The single top-level folder wrapping the whole project, if any."""
    tops = {name.split("/")[0] for name in members if "/" in name}
    if members and len(tops) == 1 and all("/" in name for name in members):
        return f"{tops.pop()}/"
    return ""


def select_sources(
    extension: str, members: list[str], entry_point: str | None
) -> list[str]:
    """Files the container script receives as ``src_file``.

    Compiled languages get every source of the project. Interpreted ones need
    a single entry point: the configured one, ``main.py``/``__main__.py`` at the
    root, or the only source file.
    """
    sources = sorted(
        name
        for name in members
        if standardize_extension(posixpath.splitext(name)[1][1:]) == extension
        and posixpath.splitext(name)[1][1:].lower() not in HEADER_EXTENSIONS
    )
    if is_compilable(extension):
        chosen = sources
    elif entry_point is not None:
        if entry_point not in members:
            raise ValueError(f"O ponto de entrada {entry_point} não está no projeto.")
        chosen = [entry_point]
    else:
        root = [name for name in INTERPRETER_ENTRY_POINTS if name in sources]
        if root:
            chosen = root[:1]
        elif len(sources) == 1:
            chosen = sources
        else:
            raise ValueError("Defina o ponto de entrada do projeto.")
    if not chosen:
        raise ValueError("O projeto não tem arquivos de código para executar.")
    for name in chosen:
        if not SAFE_SOURCE_PATH.fullmatch(name):
            raise ValueError(f"O nome {name} tem caracteres não permitidos.")
    return chosen


def header_dirs(extension: str, members: list[str]) -> list[str]:
    """Folders holding C/C++ headers, as ``-I`` arguments for the compiler.

    Folder names the script cannot pass unquoted are skipped.
    """
    if extension not in ("c", "cpp"):
        return []
    folders = {
        posixpath.dirname(name) or "."
        for name in members
        if posixpath.splitext(name)[1][1:].lower() in HEADER_EXTENSIONS
    }
    return sorted(f for f in folders if SAFE_SOURCE_PATH.fullmatch(f))


def extract_project(zip_file: zipfile.ZipFile, src_dir: str) -> list[str]:
    """Extract the project, dropping a single wrapper folder; returns members."""
    # Windows tools such as PowerShell 5.1 store "\\" as the folder separator, and
    # macOS stores accents decomposed (NFD) while programs open composed names.
    names = {
        i: unicodedata.normalize("NFC", i.filename.replace("\\", "/"))
        for i in zip_file.infolist()
    }
    kept = set(project_members(names.values()))
    infos = [i for i, name in names.items() if name in kept]
    prefix = wrapper_prefix([names[i] for i in infos])
    if len(infos) > MAX_ENTRIES:
        raise ValueError("O projeto passa do limite de arquivos.")
    root = os.path.realpath(src_dir)
    extracted: list[str] = []
    written = 0
    for info in infos:
        relative = posixpath.normpath(names[info].removeprefix(prefix))
        target = os.path.realpath(os.path.join(root, relative))
        if relative.startswith(("/", "..")) or not target.startswith(root + os.sep):
            raise ValueError(f"Caminho inválido no ZIP: {info.filename}")
        ensure_directory(os.path.dirname(target))
        with zip_file.open(info) as source, open(target, "wb") as destination:
            while chunk := source.read(64 * 1024):
                written += len(chunk)
                if written > MAX_EXTRACTED_BYTES:
                    raise ValueError(
                        "O projeto descompactado passa do limite de tamanho."
                    )
                destination.write(chunk)
        extracted.append(relative)
    return extracted


CTEST_GROUP_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
# Building GoogleTest together with the submission takes far longer than
# compiling a single program.
CTEST_COMPILATION_TIMEOUT = 120


def read_ctest_group(path: str) -> tuple[str, int]:
    """Read the group name and weight the web service stored for a case."""
    with open(path, "rb") as stream:
        data = json.loads(stream.read(4096))
    group = data.get("group") if isinstance(data, dict) else None
    weight = data.get("weight") if isinstance(data, dict) else None
    if (
        not isinstance(group, str)
        or not CTEST_GROUP_NAME.fullmatch(group)
        or type(weight) is not int
        or not 0 <= weight <= 100
    ):
        raise ValueError("Grupo de teste inválido.")
    return group, weight


def ctest_group_filter(group: str) -> str:
    """CTest ``-R`` expression for every test of one GoogleTest suite.

    Covers the names gtest_discover_tests produces for plain, parameterized
    (``Prefix/Suite.Test/0``) and typed (``Suite/0.Test``) tests.
    """
    return rf"^([^./]+/)?{group}(/[^./]+)?\."


def compilation_timeout(cfg: Config, test_cases: list[TestCase]) -> float:
    configured = cast(float, cfg.compilation_timeout)
    if any(CTEST_SUITE_FILENAME in case.files for case in test_cases):
        return max(configured, CTEST_COMPILATION_TIMEOUT)
    return configured


def policy_violation(
    cfg: Config, commit: Commit, test_cases: list[TestCase], base_dir: str
) -> str | None:
    """Check submitted code before it runs next to a teacher's unit tests."""
    src_dir = os.path.join(base_dir, str(cfg.src_dir))
    for case in test_cases:
        if CTEST_SUITE_FILENAME not in case.files:
            continue
        suite_dir = os.path.join(base_dir, f"test_{case.id}", "ctest-suite")
        if message := check_submission(src_dir, commit.student_files, suite_dir):
            return message
    return None


def extract_ctest_suite(zip_file: zipfile.ZipFile, destination: str) -> list[str]:
    """Safely extract a teacher CMake/CTest project with strict ZIP limits."""
    normalized = {
        info: unicodedata.normalize("NFC", info.filename.replace("\\", "/"))
        for info in zip_file.infolist()
    }
    kept = set(project_members(normalized.values()))
    infos = [info for info, name in normalized.items() if name in kept]
    if len(infos) > MAX_ENTRIES:
        raise ValueError("A suíte CTest passa do limite de arquivos.")
    names = [normalized[info] for info in infos]
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError("A suíte CTest contém nomes de arquivo duplicados.")
    prefix = wrapper_prefix(names)
    root = os.path.realpath(destination)
    os.makedirs(root, exist_ok=True)
    written = 0
    extracted: list[str] = []
    for info in infos:
        name = normalized[info]
        relative = posixpath.normpath(name.removeprefix(prefix))
        mode = info.external_attr >> 16
        file_type = stat.S_IFMT(mode)
        if stat.S_ISLNK(mode) or file_type not in (0, stat.S_IFREG):
            raise ValueError(f"A suíte CTest contém arquivo especial: {name}")
        target = os.path.realpath(os.path.join(root, relative))
        if (
            relative.startswith(("/", ".."))
            or any(ord(character) < 32 for character in relative)
            or "\x00" in relative
            or not target.startswith(root + os.sep)
        ):
            raise ValueError(f"Caminho inválido na suíte CTest: {name}")
        ensure_directory(os.path.dirname(target))
        with zip_file.open(info) as source, open(target, "xb") as output:
            while chunk := source.read(64 * 1024):
                written += len(chunk)
                if written > MAX_EXTRACTED_BYTES:
                    raise ValueError("A suíte CTest descompactada excede 25 MB.")
                output.write(chunk)
        extracted.append(relative)
    if "CMakeLists.txt" not in extracted:
        raise ValueError("O pacote CTest precisa conter CMakeLists.txt na raiz.")
    return extracted


async def download_commit_file(
    cfg: Config, storage_provider: StorageProvider, commit: Commit, base_dir: str
) -> None:
    """Download the commit source file into ``<base_dir>/<cfg.src_dir>``.

    Split out of :func:`copy_source_files` so the download can start
    concurrently with the prefetch database queries in ``process_commit``.
    """
    if commit.fname is None:
        raise ValueError("Commit has no filename; cannot download its source file")
    src_dir = os.path.join(base_dir, str(cfg.src_dir))
    ensure_directory(src_dir)
    destination = os.path.join(src_dir, os.path.basename(commit.fname))
    # boto3 download runs in a worker thread
    await asyncio.to_thread(storage_provider.fetch_commit_file, commit, destination)


def project_extension(
    profile: str | None, members: list[str], archive: zipfile.ZipFile
) -> tuple[str, bool]:
    makefile = any(name in MAKEFILES for name in members)
    if profile == "make":
        if not makefile:
            raise ValueError("O projeto precisa de um Makefile na raiz.")
        return "c", True
    if makefile and profile is not None:
        raise ValueError("Use o perfil Makefile para enviar um projeto com Makefile.")
    if makefile:
        # Older PHP submissions do not have a profile.
        return "c", True
    if profile not in (None, "auto"):
        return profile, False
    if profile is None:
        return deduce_language(archive), False

    counts: dict[str, int] = {}
    for name in sorted(members):
        suffix = posixpath.splitext(name)[1][1:].lower()
        extension = standardize_extension(suffix)
        if extension in ("c", "cpp", "py") and suffix not in (
            HEADER_EXTENSIONS | {"py3", "pyc"}
        ):
            counts[extension] = counts.get(extension, 0) + 1
    if not counts:
        raise ValueError(
            "O projeto não tem arquivos de código de uma linguagem aceita."
        )
    return max(counts, key=lambda extension: counts[extension]), False


async def copy_source_files(
    cfg: Config,
    data_provider: DataProvider,
    storage_provider: StorageProvider,
    commit: Commit,
    base_dir: str,
    semaphore: asyncio.Semaphore,
) -> None:
    """Copy the exercise's extra source files into ``<base_dir>/<cfg.src_dir>``.

    The commit file itself was already downloaded concurrently with the
    prefetch queries (see :func:`download_commit_file`); zip handling happens
    here. Exercise-file downloads are independent of each other and run
    concurrently, bounded by ``semaphore``.
    """
    fname = commit.fname
    if fname is None:
        raise ValueError("Commit has no filename; cannot copy its source files")
    src_dir = os.path.join(base_dir, str(cfg.src_dir))
    destination = os.path.join(src_dir, os.path.basename(fname))

    set_extension(commit)
    extension = commit.extension
    archive = os.path.basename(fname) if extension == "zip" else None
    if extension == "zip":
        profile, entry_point, commit.zip_image = await data_provider.fetch_zip_profile(
            commit
        )
        with zipfile.ZipFile(destination) as zip_file:
            members = extract_project(zip_file, src_dir)
            extension, commit.is_make = project_extension(profile, members, zip_file)
        commit.extension = extension
        commit.language = language_from_extension(extension)
        commit.zip_language = "make" if commit.is_make else extension
        if not commit.is_make:
            commit.src_files = select_sources(extension, members, entry_point)
            if not is_compilable(extension):
                commit.entry_point = commit.src_files[0]
            commit.include_dirs = header_dirs(extension, members)
    elif extension is not None:
        commit.language = language_from_extension(extension)
    commit.is_compilable = is_compilable(extension)

    # Copy files uploaded with exercise
    fnames = await data_provider.fetch_exercise_files(commit)
    # What the student wrote: everything extracted so far, except the archive
    # itself and files the teacher's copies are about to replace.
    replaced = {os.path.basename(name) for name in fnames}
    commit.student_files = [
        relative
        for folder, _, names in os.walk(src_dir)
        for name in names
        if (relative := os.path.relpath(os.path.join(folder, name), src_dir))
        not in replaced | {archive}
    ]

    async def copy_exercise_file(fname: str) -> None:
        source = os.path.join(str(commit.real_exercise_id), fname)
        file_destination = os.path.join(src_dir, os.path.basename(fname))
        async with semaphore:
            await asyncio.to_thread(
                storage_provider.fetch_exercise_file, source, file_destination
            )

    results = await asyncio.gather(
        *(copy_exercise_file(fname) for fname in fnames), return_exceptions=True
    )
    raise_first_error(results)


async def copy_test_case_files(
    storage_provider: StorageProvider,
    test_cases: list[TestCase],
    base_dir: str,
    semaphore: asyncio.Semaphore,
) -> None:
    """Download every test case's input and additional files concurrently.

    Each test case's downloads are independent of the others', so one task per
    test case runs in parallel, bounded by ``semaphore``. Directory creation
    stays per test case, right before that case's additional files are
    downloaded.
    """

    async def copy_one(test_case: TestCase) -> None:
        # Copy test case input file (boto3 call in a worker thread)
        dest = os.path.join(base_dir, f"{test_case.id}.in")
        async with semaphore:
            await asyncio.to_thread(
                storage_provider.fetch_test_case_input_file, test_case, dest
            )

        # Copy additional files uploaded to this test case
        test_case_dir = os.path.join(base_dir, f"test_{test_case.id}")
        ensure_directory(test_case_dir)
        async with semaphore:
            await asyncio.to_thread(
                storage_provider.fetch_test_case_files, test_case, test_case_dir
            )
        # Read now, before any submitted code can touch the workspace.
        if CTEST_GROUP_FILENAME in test_case.files:
            test_case.ctest_group, test_case.weight = read_ctest_group(
                os.path.join(test_case_dir, CTEST_GROUP_FILENAME)
            )
        if CTEST_SUITE_FILENAME in test_case.files:
            archive_path = os.path.join(test_case_dir, CTEST_SUITE_FILENAME)
            with zipfile.ZipFile(archive_path) as suite_zip:
                extract_ctest_suite(
                    suite_zip, os.path.join(test_case_dir, "ctest-suite")
                )

    results = await asyncio.gather(
        *(copy_one(test_case) for test_case in test_cases), return_exceptions=True
    )
    raise_first_error(results)


def create_container_cfg_file(
    cfg: Config, commit: Commit, test_cases: list[TestCase], base_dir: str
) -> None:
    container_cfg: list[tuple[str, object, bool]] = [
        ("monitor_max_fs", cfg.monitor_max_file_size, False),
        (
            "monitor_max_ms",
            commit.language.monitor_memory_limit
            if commit.language and commit.language.monitor_memory_limit is not None
            else cfg.monitor_max_mem_size,
            False,
        ),
        ("compilation_timeout", compilation_timeout(cfg, test_cases), False),
        ("src_file", " ".join(commit.src_files or [str(commit.fname)]), True),
        ("include_flags", " ".join(f"-I{d}" for d in commit.include_dirs), True),
    ]
    container_cfg.extend(
        [(f"t_{test.id}", test.cpu_time, False) for test in test_cases]
    )
    # Filters travel in the config file, which the submission cannot pre-create.
    container_cfg.extend(
        (f"f_{test.id}", ctest_group_filter(test.ctest_group), True)
        for test in test_cases
        if test.ctest_group
    )
    with open(os.path.join(base_dir, str(cfg.container_cfg_file)), "w") as cfg_file:
        for cfg_item in container_cfg:
            if cfg_item[2]:  # value needs shell quoting
                print(f"{cfg_item[0]}='{cfg_item[1]}'", file=cfg_file)
            else:
                print(f"{cfg_item[0]}={cfg_item[1]}", file=cfg_file)


def prepare_output_file(cfg: Config, commit: Commit, base_dir: str) -> str:
    """Zip the container's output directory.

    The directory lives on a volume the submitted program can write, so it may
    hold symbolic links, FIFOs or a replaced directory. Only regular files are
    packaged, each opened without following links, so nothing outside the
    directory is read, truncated or waited on.
    """

    def should_truncate(fname: str) -> bool:
        return fname.endswith((".output", ".error"))

    output_dir = os.path.join(base_dir, str(cfg.output_files_dir))
    max_size = cast(int, cfg.max_output_file_size)
    basename = str(commit.id)
    if commit.grading_lease:
        # A worker that loses its lease may still finish writing this artifact.
        basename += f"-{commit.grading_lease.hex}"
    output_fname = os.path.join(base_dir, f"{basename}.zip")
    with zipfile.ZipFile(output_fname, "w") as output_file:
        if os.path.islink(output_dir) or not os.path.isdir(output_dir):
            return output_fname
        for dir_path, _, fnames in os.walk(output_dir):
            for fname in fnames:
                fs_fname = os.path.join(dir_path, fname)
                ar_dirname = os.path.dirname(fs_fname).replace(output_dir, ".")
                ar_fname = os.path.normpath(os.path.join(ar_dirname, fname))
                _add_regular_file(
                    output_file,
                    fs_fname,
                    ar_fname,
                    max_size if should_truncate(fs_fname) else None,
                )
    return output_fname


def _add_regular_file(
    archive: zipfile.ZipFile, path: str, arcname: str, truncate_to: int | None
) -> None:
    flags = os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        descriptor = os.open(path, flags | (os.O_RDWR if truncate_to else os.O_RDONLY))
    except OSError:
        return  # a link, an unreadable file or anything else not ours to read
    status = os.fstat(descriptor)
    if not stat.S_ISREG(status.st_mode):
        os.close(descriptor)
        return
    with os.fdopen(descriptor, "rb+" if truncate_to else "rb") as handle:
        if truncate_to is not None and status.st_size > truncate_to:
            handle.truncate(truncate_to)
        info = zipfile.ZipInfo.from_file(path, arcname)
        info.file_size = min(status.st_size, truncate_to or status.st_size)
        info.external_attr = (status.st_mode & 0xFFFF) << 16
        with archive.open(info, "w", force_zip64=info.file_size >= 2**31) as target:
            shutil.copyfileobj(handle, target)


def workspace_usage(base_dir: str) -> tuple[int, int]:
    """Count regular files and bytes written in a commit workspace.

    The submission controls the workspace, so links and special files are
    counted as zero: the purpose is to bound what can fill the host volume,
    not to follow what the program points at.
    """
    files = total = 0
    for directory, _, names in os.walk(base_dir, followlinks=False):
        for name in names:
            path = os.path.join(directory, name)
            try:
                status = os.lstat(path)
            except OSError:
                continue
            if not stat.S_ISREG(status.st_mode):
                continue
            files += 1
            total += status.st_size
    return files, total


def workspace_within_limits(
    base_dir: str, max_bytes: int, max_files: int
) -> tuple[bool, int, int]:
    files, total = workspace_usage(base_dir)
    return total <= max_bytes and files <= max_files, files, total


def cleanup_tests(base_dir: str) -> None:
    if os.path.isdir(base_dir):
        # Errors propagate: no error handler is passed, so rmtree() raises on
        # the first failure. The previous onexc handler re-raised the same
        # exception, which is equivalent but crashed on Python 3.12+ where
        # the handler receives the exception itself, not a 3-tuple.
        shutil.rmtree(base_dir)
