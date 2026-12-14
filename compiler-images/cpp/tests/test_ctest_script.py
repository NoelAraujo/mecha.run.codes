"""Run the real base + C++ scripts on the host with a stand-in monitor.

Needs cmake, g++ and an installed GoogleTest that find_package can locate (set
CMAKE_PREFIX_PATH if it is not in a system folder).
The container's resource limits and monitor are not exercised here.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

IMAGES = Path(__file__).resolve().parents[2]
GOOGLETEST = os.environ.get("CMAKE_PREFIX_PATH") or Path("/usr/lib/x86_64-linux-gnu/cmake/GTest").is_dir()

MONITOR = """#!/usr/bin/env bash
while getopts f:m:i:o:e:c: opt; do
  case $opt in i) in=$OPTARG;; o) out=$OPTARG;; e) err=$OPTARG;; c) cmd=$OPTARG;; esac
done
set -f
$cmd <"${in:-/dev/null}" >"$out" 2>"$err"
printf '[info]\\nexit_status=%s\\nsignal=\\ntime=0\\n' "$?"
"""

# Same shape as the CES-12 labs: downloads GoogleTest, takes the student code
# from CES12_SRC, never calls enable_testing() and reads ../data.
CMAKE = """cmake_minimum_required(VERSION 3.14)
project(lab LANGUAGES CXX)
include(FetchContent)
FetchContent_Declare(googletest URL https://invalid.example/googletest.zip)
FetchContent_MakeAvailable(googletest)
include(GoogleTest)
SET(CES12_SRC "src" CACHE FILEPATH "student")
include_directories(${CES12_SRC})
FILE(GLOB S ${CES12_SRC}/*.cpp)
add_executable(labtests test/lab.cpp ${S})
target_link_libraries(labtests gtest gtest_main)
gtest_discover_tests(labtests)
"""

TESTS = """#include <gtest/gtest.h>
#include <fstream>
#include "dobro.h"
TEST(Basico, Dobra) { EXPECT_EQ(4, dobro(2)); }
TEST(Arquivo, LeDados) {
  std::ifstream in("../data/n.txt"); int n = 0; in >> n;
  EXPECT_EQ(42, dobro(n));
}
TEST(Dificil, Negativo) { EXPECT_EQ(0, dobro(-1)); }
"""


@unittest.skipUnless(
    GOOGLETEST and shutil.which("cmake") and shutil.which("g++"),
    "needs cmake, g++ and an installed GoogleTest",
)
class CTestScriptTests(unittest.TestCase):
    def test_each_group_is_graded_alone_from_a_single_build(self):
        status = self.grade("int dobro(int x) { return 2 * x; }\n")
        self.assertEqual(
            status, {1: "exit_status=0", 2: "exit_status=0", 3: "exit_status=8"}
        )

    def test_ending_the_process_successfully_does_not_pass_a_group(self):
        # The engine rejects this code earlier; the runner must not trust that.
        status = self.grade(
            "#include <cstdlib>\nint dobro(int) { std::_Exit(0); }\n"
        )
        self.assertEqual(
            status, {1: "exit_status=8", 2: "exit_status=8", 3: "exit_status=8"}
        )

    def grade(self, solution):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            work = root / "work"
            (work / "src").mkdir(parents=True)
            (work / "src/dobro.h").write_text("int dobro(int);\n")
            (work / "src/dobro.cpp").write_text(solution)
            config = ["compilation_timeout=300", "src_file='dobro.cpp'"]
            for case_id, group in enumerate(("Basico", "Arquivo", "Dificil"), 1):
                suite = work / f"test_{case_id}/ctest-suite"
                (suite / "test").mkdir(parents=True)
                (suite / "data").mkdir()
                (suite / "CMakeLists.txt").write_text(CMAKE)
                (suite / "test/lab.cpp").write_text(TESTS)
                (suite / "data/n.txt").write_text("21\n")
                (work / f"{case_id}.in").write_text("")
                config.append(f"f_{case_id}='^([^./]+/)?{group}(/[^./]+)?\\.'")
                config.append(f"t_{case_id}=30")
            (work / "container.config").write_text("\n".join(config) + "\n")
            monitor = root / "monitor"
            monitor.write_text(MONITOR)
            monitor.chmod(0o755)
            script = (IMAGES / "base/base-script.sh").read_text()
            script += (IMAGES / "cpp/cpp-script.sh").read_text()
            script = script.replace("monitor_bin=/usr/bin/monitor", f"monitor_bin={monitor}")
            (root / "run.sh").write_text(script)

            done = subprocess.run(
                ["bash", str(root / "run.sh")],
                cwd=work,
                env={
                    **os.environ,
                },
                capture_output=True,
                text=True,
                timeout=600,
            )

            log = done.stdout + done.stderr
            error = work / "compilation.err"
            self.assertTrue(error.exists(), log)
            self.assertEqual(error.read_text(), "", log)
            status = {
                n: (work / f"{n}.monitor_out").read_text().splitlines()[1]
                for n in (1, 2, 3)
            }
            for case_id in (1, 2, 3):
                report = (work / f"test_{case_id}/ctest-report.xml").read_text()
                self.assertEqual(report.count("<testcase "), 1)
            built = (work / "compilation.out").read_text()
            self.assertEqual(built.count("Build files have been written"), 1)
            # Build trees must not count against the workspace quota.
            self.assertFalse((work / "ctest-suites").exists())
            return status


if __name__ == "__main__":
    unittest.main()
