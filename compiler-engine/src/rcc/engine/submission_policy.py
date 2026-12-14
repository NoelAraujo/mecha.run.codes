"""Reject submissions that could fake the result of an in-process unit test.

The student's code runs inside the same process as the assertions, so it could
end the run successfully, replace ``main`` or GoogleTest, or rewrite files the
grader reads. This textual check closes the direct ways of doing that. It is a
barrier, not a proof: it does not defend against deliberate memory corruption.
"""

import os
import re

POLICY_PREFIX = "Uso não permitido em exercícios com testes unitários"
CODE_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".hxx",
    ".inc",
    ".ipp",
    ".tpp",
    ".def",
}
BINARY_SUFFIXES = {".o", ".obj", ".a", ".so", ".lib", ".dll", ".gch", ".pch"}
MAX_SCANNED_BYTES = 2_000_000

FORBIDDEN_NAMES = frozenset(
    """exit _exit _Exit quick_exit atexit at_quick_exit on_exit pthread_exit
    thrd_exit __builtin_exit __builtin__exit __builtin__Exit
    system popen fork vfork clone execl execle execlp execv execve execvp
    execvpe posix_spawn posix_spawnp syscall ptrace
    asm __asm __asm__ dlopen dlsym mprotect mmap
    getenv secure_getenv setenv putenv unsetenv
    fopen freopen fdopen ofstream fstream filesystem creat openat unlink rmdir
    rename constructor destructor redefine_extname _Pragma
    main testing RUN_ALL_TESTS InitGoogleTest TEST TEST_F TEST_P TYPED_TEST
    FAIL SUCCEED ADD_FAILURE""".split()  # noqa: SIM905
)
FORBIDDEN_PREFIXES = ("GTEST", "EXPECT_", "ASSERT_", "__cxa", "__libc", "_ZN")
FORBIDDEN_HEADERS = re.compile(
    r"^(unistd\.h|fcntl\.h|dlfcn\.h|spawn\.h|fstream|filesystem|"
    r"(c?signal|signal\.h)|sys/.*|linux/.*|gtest/.*|gmock/.*)$"
)
KEYWORDS = frozenset(
    """auto bool break case catch char class const constexpr continue default
    delete do double else enum explicit false float for friend goto if inline
    int long namespace new noexcept nullptr operator private protected public
    return short signed sizeof static struct switch template this throw true
    try typedef typename union unsigned using virtual void volatile while""".split()  # noqa: SIM905
)

# Order matters: raw strings and numbers (with digit separators) must be
# consumed before the quote characters they contain look like literals.
TOKEN = re.compile(
    r"""(?P<comment>//[^\n]*|/\*.*?\*/)
    |(?P<raw>(?:u8|[uUL])?R"(?P<delim>[^ ()\\\n]*)\(.*?\)(?P=delim)")
    |(?P<word>(?!(?:u8|[uUL])["'])[A-Za-z_]\w*)
    |(?P<number>\.?\d(?:'?[\w.]|[eEpP][+-])*)
    |(?P<literal>(?:u8|[uUL])?(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'))
    """,
    re.DOTALL | re.VERBOSE,
)
INCLUDE = re.compile(
    r"^[ \t]*(?:#|%:)[ \t]*include(?:_next)?\b[ \t]*(.*)$", re.MULTILINE
)
DEFINE = re.compile(r"^[ \t]*#[ \t]*(define|undef)[ \t]+([A-Za-z_]\w*)", re.MULTILINE)


def _without_comments(code: str) -> str:
    return TOKEN.sub(
        lambda m: re.sub(r"[^\n]", " ", m[0]) if m["comment"] else m[0], code
    )


def _without_literals(code: str) -> str:
    return TOKEN.sub(lambda m: '""' if m["literal"] or m["raw"] else m[0], code)


def _identifiers(code: str) -> set[str]:
    return {m["word"] for m in TOKEN.finditer(code) if m["word"]}


def _read(path: str) -> bytes:
    with open(path, "rb") as stream:
        return stream.read(MAX_SCANNED_BYTES + 1)


def _package_names(suite_dir: str) -> tuple[set[str], set[str]]:
    """File names of the teacher package and identifiers its code uses."""
    files: set[str] = set()
    identifiers: set[str] = set()
    for folder, _, names in os.walk(suite_dir):
        for name in names:
            if os.path.splitext(name)[1].lower() not in CODE_SUFFIXES:
                continue
            files.add(name.casefold())
            code = _read(os.path.join(folder, name)).decode("utf-8", "replace")
            identifiers |= _identifiers(_without_literals(_without_comments(code)))
    return files, identifiers


def _check_code(
    code: str, test_names: set[str], unscanned: set[str]
) -> tuple[str, int] | None:
    """Return ``(what, offset)`` for the first forbidden construct."""
    code = _without_comments(code)
    for match in INCLUDE.finditer(code):
        target = re.match(r'(?:<([^>]*)>|"([^"]*)")\s*$', match[1].strip())
        if not target:
            return "#include indireto", match.start()
        system, local = target[1], target[2]
        name = system if system is not None else local
        suffix = os.path.splitext(name)[1].lower()
        if (
            name.startswith("/")
            or ".." in name.split("/")
            or FORBIDDEN_HEADERS.match(name)
            or (local is not None and suffix not in CODE_SUFFIXES)
            or name in unscanned
        ):
            return f"#include de {name}", match.start()
    code = _without_literals(code)
    for pattern, what in (
        (r"##|%:|\?\?[=/'()!<>-]", "colagem de tokens ou trígrafo"),
        (r"\\", "barra invertida fora de texto"),
        (r"#[ \t]*pragma[ \t]+weak", "#pragma weak"),
    ):
        if match := re.search(pattern, code):
            return what, match.start()
    for match in DEFINE.finditer(code):
        if match[1] == "undef":
            return "#undef", match.start()
        if match[2] in KEYWORDS or match[2] in test_names:
            return f"#define de {match[2]}", match.start()
    for match in TOKEN.finditer(code):
        word = match["word"]
        if word and (word in FORBIDDEN_NAMES or word.startswith(FORBIDDEN_PREFIXES)):
            return word, match.start()
    return None


def check_submission(src_dir: str, files: list[str], suite_dir: str) -> str | None:
    """Return a message for the student, or ``None`` when the code is accepted."""
    package_files, test_names = _package_names(suite_dir)
    # Files read as text below; the others must never reach the compiler.
    unscanned = {
        name
        for name in files
        if os.path.splitext(name)[1].lower() not in CODE_SUFFIXES | {""}
    }
    total = 0
    for name in sorted(files):
        path = os.path.join(src_dir, name)
        suffix = os.path.splitext(name)[1].lower()
        parts = name.split("/")
        if parts[0] in ("gtest", "gmock") or parts[-1].casefold() in package_files:
            return f"{POLICY_PREFIX}: {name} substitui um arquivo dos testes."
        if os.path.islink(path) or suffix in BINARY_SUFFIXES:
            return f"{POLICY_PREFIX}: envie apenas código-fonte ({name})."
        data = _read(path)
        total += len(data)
        if total > MAX_SCANNED_BYTES:
            return f"{POLICY_PREFIX}: os arquivos enviados excedem 2 MB."
        if b"\0" in data:
            return f"{POLICY_PREFIX}: envie apenas código-fonte ({name})."
        # A file without suffix can shadow a standard header.
        if suffix and suffix not in CODE_SUFFIXES:
            continue
        # Join continued lines first, so a split name cannot hide.
        code = re.sub(r"\\[ \t\r]*\n", "", data.decode("utf-8", "replace"))
        if found := _check_code(code, test_names, unscanned):
            what, offset = found
            line = code.count("\n", 0, offset) + 1
            return f"{POLICY_PREFIX}: {what} ({name}, linha {line})."
    return None
