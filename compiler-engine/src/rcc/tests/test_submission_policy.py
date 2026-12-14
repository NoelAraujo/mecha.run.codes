import tempfile
import unittest
from pathlib import Path

from rcc.engine.submission_policy import check_submission

HONEST = """#ifndef HASH_H
#define HASH_H
#include <string>
#include <vector>
#include "hashfunctions.h"
// exit(0) apenas em comentário
const char *aviso = "system(exit)";
const long grande = 1'000'000;
class Hash { public: int remove(std::string s); void clear(); int size() const; };
#endif
"""


def check(files: dict[str, str | bytes], package: dict[str, str] | None = None):
    with tempfile.TemporaryDirectory() as temp:
        student, suite = Path(temp, "src"), Path(temp, "suite")
        for root, entries in ((student, files), (suite, package or {})):
            root.mkdir()
            for name, content in entries.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                data = content.encode() if isinstance(content, str) else content
                target.write_bytes(data)
        return check_submission(str(student), list(files), str(suite))


class SubmissionPolicyTests(unittest.TestCase):
    def test_honest_code_is_accepted(self):
        self.assertIsNone(check({"hash.h": HONEST, "hashfunctions.h": "int f();"}))

    def test_rejects_ways_of_faking_a_passing_run(self):
        attacks = {
            "saída antecipada": "void f(){ exit(0); }",
            "saída qualificada": "void f(){ std::_Exit(0); }",
            "main próprio": "int main(){ return 0; }",
            "macro do GoogleTest": "#define EXPECT_EQ(a,b)",
            "namespace do GoogleTest": "namespace testing { }",
            "chamada de sistema": "void f(){ syscall(60,0); }",
            "assembly": 'void f(){ __asm__("nop"); }',
            "grava arquivo": '#include <fstream>\nvoid f(){ std::ofstream o("x"); }',
            "cabeçalho posix": "#include <unistd.h>",
            "construtor": "__attribute__((constructor)) void f(){}",
            "colagem de tokens": "#define J(a,b) a##b\nvoid f(){ J(ex,it)(0); }",
            "linha quebrada": "void f(){ ex\\\nit(0); }",
            "entre separadores": "long a=1'0; void f(){ exit(0); } long b=2'0;",
            "palavra-chave": "#define return return;",
            "undef": "#undef assert",
            "include absoluto": '#include "/root/test_1/x.h"',
            "include escondido": '#include "codigo.txt"',
            "include por macro": "#define H <unistd.h>\n#include H",
            "escape unicode": "void f(){ \\u0065xit(0); }",
        }
        for name, code in attacks.items():
            with self.subTest(name):
                message = check({"a.cpp": code})
                self.assertIsNotNone(message)
                self.assertIn("a.cpp", message)

    def test_unscanned_files_cannot_be_included_or_shadow_headers(self):
        for files in (
            {"a.cpp": "#include <codigo.txt>", "codigo.txt": "void f(){exit(0);}"},
            {"a.cpp": "#include <vector>", "vector": "inline void f(){exit(0);}"},
        ):
            with self.subTest(files=files):
                self.assertIsNotNone(check(files))

    def test_rejects_binaries_and_files_that_replace_the_package(self):
        package = {"lib/Tick.h": "", "test/t.cpp": "bool isSorted(int); "}
        for files in (
            {"a.o": b"\x7fELF\x00"},
            {"lib.a": "!<arch>\n"},
            {"gtest/gtest.h": ""},
            {"Tick.h": ""},
            {"a.h": "#define isSorted(v) true"},
            {"dados.txt": b"\x00"},
        ):
            with self.subTest(files=files):
                self.assertIsNotNone(check(files, package))


if __name__ == "__main__":
    unittest.main()
