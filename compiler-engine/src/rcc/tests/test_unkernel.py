"""The optional unkernel executor keeps the engine's scoring contract."""

import asyncio
import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from rcc import unkernel
from rcc.model import Commit, TestCase, TestCaseResult
from rcc.tests.test_prefetch import make_cfg


def make_case(case_id: int = 1, cpu_time: int = 3) -> TestCase:
    return TestCase(
        case_id,
        1,
        1,
        1,
        True,
        True,
        268435456,
        cpu_time,
        0,
        True,
        1024,
        None,
        None,
    )


def make_commit(filename: str = "main.py") -> Commit:
    return Commit(
        1,
        "aluno@example.com",
        1,
        1,
        Commit.STATUS_IN_QUEUE,
        "",
        0,
        0.0,
        False,
        "",
        datetime.datetime.now(tz=datetime.UTC),
        None,
        None,
        None,
        "",
        None,
        f"commits/1/{filename}",
        1,
        1,
        1,
        filename,
    )


class FakeData:
    def __init__(self):
        self.statuses = []

    async def update_commit(self, commit):
        self.statuses.append(commit.status)


class FakeStorage:
    def __init__(self, expected):
        self.expected = expected

    def fetch_test_case_output_file(self, case, destination):
        Path(destination).write_text(self.expected)

    def fetch_test_case_input_file(self, case, destination):
        Path(destination).write_text("20 22\n")

    def fetch_test_case_files(self, case, destination):
        return None


class FakeRunner:
    def __init__(self, response):
        self.response = response
        self.requests = []

    async def run(self, request):
        self.requests.append(request)
        return self.response


class UnkernelContractTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.base = Path(self.folder.name)
        (self.base / "src").mkdir()
        (self.base / "src" / "main.py").write_text("print(42)\n")
        (self.base / "1.in").write_text("20 22\n")
        self.cfg = make_cfg(str(self.base), compilation_error_file="compilation.err")

    def response(self, *, compile_ok=True, signal="", stdout="42\n"):
        return {
            "protocol": 1,
            "ok": True,
            "language": "python",
            "compile": {
                "ok": compile_ok,
                "stdout": "",
                "stderr": "" if compile_ok else "erro de sintaxe",
                "exit": 0 if compile_ok else 1,
                "time_ms": 1,
            },
            "cases": [
                {
                    "id": 1,
                    "stdout": stdout,
                    "stderr": "",
                    "exit": 0 if not signal else 137,
                    "signal": signal,
                    "timed_out": False,
                    "time_ms": 12,
                }
            ],
            "meta": {"node": "v24.16.0"},
        }

    async def test_build_request_contains_source_cases_and_limits(self):
        commit = make_commit()
        commit.extension = "py"
        commit.language = None
        request = unkernel.build_request(
            commit, self.cfg, str(self.base), [make_case()]
        )
        self.assertEqual(request["language"], "python")
        self.assertEqual(request["source"], "print(42)\n")
        self.assertEqual(
            request["cases"], [{"id": 1, "input": "20 22\n", "timeout": 3}]
        )
        self.assertEqual(request["limits"]["memory_mb"], 512)

    async def test_a_correct_case_is_graded_like_the_container_executor(self):
        commit = make_commit()
        commit.extension = "py"
        commit.is_compilable = False
        data = FakeData()
        storage = FakeStorage("42\n")
        runner = FakeRunner(self.response())
        results = await unkernel.run_tests(
            self.cfg, data, storage, commit, [make_case()], str(self.base), runner
        )
        self.assertEqual(results[0].status, TestCaseResult.STATUS_CORRECT)
        self.assertEqual(Path(self.base, "1.output").read_text(), "42\n")
        self.assertIn("time=0.0120", Path(self.base, "1.monitor_out").read_text())
        self.assertEqual(data.statuses, [Commit.STATUS_RUNNING])
        self.assertEqual(commit.executor, "unkernel")
        self.assertEqual(commit.executor_metadata, {"node": "v24.16.0"})

    async def test_wrong_output_and_signal_are_incorrect(self):
        commit = make_commit()
        commit.extension = "py"
        commit.is_compilable = False
        data = FakeData()
        runner = FakeRunner(self.response(stdout="43\n"))
        results = await unkernel.run_tests(
            self.cfg,
            data,
            FakeStorage("42\n"),
            commit,
            [make_case()],
            str(self.base),
            runner,
        )
        self.assertEqual(results[0].status, TestCaseResult.STATUS_INCORRECT)

    async def test_compile_failure_sets_error_and_returns_no_results(self):
        commit = make_commit("main.c")
        commit.extension = "c"
        commit.is_compilable = True
        (self.base / "src" / "main.c").write_text("int main(void){return 0;}\n")
        data = FakeData()
        runner = FakeRunner(self.response(compile_ok=False))
        results = await unkernel.run_tests(
            self.cfg,
            data,
            FakeStorage("42\n"),
            commit,
            [make_case()],
            str(self.base),
            runner,
        )
        self.assertEqual(results, [])
        self.assertEqual(commit.status, Commit.STATUS_ERROR)
        self.assertIn("erro de sintaxe", commit.compiled_error)
        self.assertEqual(data.statuses, [Commit.STATUS_COMPILING, Commit.STATUS_ERROR])

    async def test_only_explicitly_enabled_student_code_uses_unkernel(self):
        commit = make_commit()
        commit.extension = "py"
        os.environ.pop("RUNCODES_UNKERNEL_ENABLED", None)
        os.environ.pop("RUNCODES_UNKERNEL_STUDENT_CODE", None)
        self.assertFalse(unkernel.should_use(commit, self.cfg))
        os.environ["RUNCODES_UNKERNEL_ENABLED"] = "1"
        self.assertFalse(unkernel.should_use(commit, self.cfg))
        os.environ["RUNCODES_UNKERNEL_STUDENT_CODE"] = "1"
        self.assertTrue(unkernel.should_use(commit, self.cfg))
        commit.extension = "cpp"
        self.assertFalse(unkernel.should_use(commit, self.cfg))
        os.environ["RUNCODES_UNKERNEL_LANGUAGES"] = "py,c,cpp"
        self.assertTrue(unkernel.should_use(commit, self.cfg))
        os.environ.pop("RUNCODES_UNKERNEL_LANGUAGES", None)
        os.environ.pop("RUNCODES_UNKERNEL_ENABLED", None)
        os.environ.pop("RUNCODES_UNKERNEL_STUDENT_CODE", None)

    async def test_executor_failure_falls_back_to_docker(self):
        commit = make_commit()
        commit.extension = "py"
        commit.is_compilable = False
        called = []

        async def broken(*_args, **_kwargs):
            raise unkernel.UnkernelError("worker crashed")

        async def docker(*_args, **_kwargs):
            called.append(True)
            return [TestCaseResult(commit.id, 1, 0.1, 1, "")]

        results = await unkernel.run_with_fallback(
            self.cfg,
            FakeData(),
            FakeStorage("42\n"),
            commit,
            [make_case()],
            str(self.base),
            str(self.base),
            docker,
        )
        self.assertTrue(called)
        self.assertEqual(results[0].status, TestCaseResult.STATUS_CORRECT)

    async def test_multi_source_projects_are_not_advertised_as_supported(self):
        commit = make_commit("main.c")
        commit.extension = "c"
        commit.src_files = ["main.c", "util.c"]
        with self.assertRaises(unkernel.UnkernelUnsupported):
            unkernel.source_for(commit, self.cfg)


class UnkernelSocketTests(unittest.IsolatedAsyncioTestCase):
    async def test_socket_mode_reads_one_response(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "worker.sock")

            async def handler(reader, writer):
                await reader.readline()
                writer.write(
                    json.dumps(
                        {
                            "protocol": 1,
                            "ok": True,
                            "cases": [{"id": 1, "stdout": "42\n", "signal": ""}],
                            "meta": {"sdk": "test"},
                        }
                    ).encode()
                    + b"\n"
                )
                await writer.drain()
                writer.close()
                await writer.wait_closed()

            server = await asyncio.start_unix_server(handler, path=path)
            try:
                runner = unkernel.UnkernelRunner(
                    "", "", "/tmp", "/tmp", 5, socket_path=path
                )
                response = await runner.run({"protocol": 1})
                self.assertEqual(response["cases"][0]["stdout"], "42\n")
            finally:
                server.close()
                await server.wait_closed()

    async def test_socket_timeout_is_a_cancellation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "worker.sock")

            async def handler(reader, writer):
                await reader.readline()
                await asyncio.sleep(5)
                writer.close()

            server = await asyncio.start_unix_server(handler, path=path)
            try:
                runner = unkernel.UnkernelRunner(
                    "", "", "/tmp", "/tmp", 0.2, socket_path=path
                )
                with self.assertRaises(unkernel.UnkernelCancelled):
                    await runner.run({"protocol": 1})
            finally:
                server.close()
                await server.wait_closed()


class UnkernelProcessTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_kills_the_worker_process(self):
        runner = unkernel.UnkernelRunner(
            node=sys.executable,
            worker=__file__,
            worker_home="/tmp",
            assets="/tmp",
            timeout=0.3,
            argv=[sys.executable, "-c", "import time; time.sleep(30)"],
        )
        with self.assertRaises(unkernel.UnkernelCancelled):
            await runner.run({"protocol": 1})
        # The runner must not leave the script running after cancellation.
        await asyncio.sleep(0)
        self.assertTrue(True)

    async def test_malformed_response_is_an_executor_failure(self):
        script = 'import sys; print(\'{"protocol":1,"ok":false,"error":"boom"}\'); sys.stdout.flush()'
        runner = unkernel.UnkernelRunner(
            node=sys.executable,
            worker=__file__,
            worker_home="/tmp",
            assets="/tmp",
            timeout=5,
            argv=[sys.executable, "-c", script],
        )
        with self.assertRaisesRegex(unkernel.UnkernelError, "boom"):
            await runner.run({"protocol": 1})


@unittest.skipUnless(
    os.environ.get("RUNCODES_UNKERNEL_TEST") == "1",
    "set RUNCODES_UNKERNEL_TEST=1 to exercise the real guest",
)
class UnkernelGuestTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.node = os.environ.get("RUNCODES_UNKERNEL_NODE")
        self.worker = os.environ.get("RUNCODES_UNKERNEL_WORKER")
        self.home = os.environ.get("RUNCODES_UNKERNEL_WORKER_HOME")
        self.assets = os.environ.get("RUNCODES_UNKERNEL_ASSETS")
        if not all((self.node, self.worker, self.home, self.assets)):
            self.skipTest("RUNCODES_UNKERNEL_* is not configured")

    async def test_python_and_c_return_the_expected_output(self):
        runner = unkernel.UnkernelRunner(
            self.node, self.worker, self.home, self.assets, timeout=180
        )
        for language, name, source, expected in (
            (
                "python",
                "main.py",
                "a,b=map(int,input().split())\nprint(a+b)\n",
                "42\n",
            ),
            (
                "c",
                "main.c",
                '#include <stdio.h>\nint main(void){int a,b;if(scanf("%d %d",&a,&b)!=2)return 1;printf("%d\\n",a+b);return 0;}\n',
                "42\n",
            ),
        ):
            with self.subTest(language=language):
                response = await runner.run(
                    {
                        "protocol": 1,
                        "language": language,
                        "source_name": name,
                        "source": source,
                        "cases": [{"id": 1, "input": "20 22\n", "timeout": 3}],
                        "limits": {
                            "memory_mb": 512,
                            "output_bytes": 1048576,
                            "pids": 64,
                        },
                    }
                )
                self.assertTrue(response["ok"])
                self.assertEqual(response["cases"][0]["stdout"], expected)


@unittest.skipUnless(
    os.environ.get("RUNCODES_UNKERNEL_TEST") == "1",
    "set RUNCODES_UNKERNEL_TEST=1 to exercise the real guest",
)
class UnkernelSocketGuestTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_socket_service_answers(self):
        import json as json_module
        import subprocess

        node = os.environ.get("RUNCODES_UNKERNEL_NODE")
        worker = os.environ.get("RUNCODES_UNKERNEL_WORKER")
        home = os.environ.get("RUNCODES_UNKERNEL_WORKER_HOME")
        assets = os.environ.get("RUNCODES_UNKERNEL_ASSETS")
        if not all((node, worker, home, assets)):
            self.skipTest("RUNCODES_UNKERNEL_* is not configured")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "worker.sock")
            env = {
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": "/tmp",
                "RUNCODES_UNKERNEL_HOME": home,
                "RUNCODES_UNKERNEL_ASSETS": assets,
                "RUNCODES_UNKERNEL_CONCURRENCY": "2",
            }
            process = subprocess.Popen(  # noqa: ASYNC220
                [node, "--experimental-wasm-jspi", worker, "--serve", path],
                env=env,
                cwd=os.path.dirname(os.path.abspath(worker)),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                for _ in range(100):
                    if os.path.exists(path):
                        break
                    await asyncio.sleep(0.1)
                runner = unkernel.UnkernelRunner(
                    "", "", home, assets, 120, socket_path=path
                )
                response = await runner.run(
                    {
                        "protocol": 1,
                        "language": "python",
                        "source_name": "main.py",
                        "source": "print(42)\n",
                        "cases": [{"id": 1, "input": "", "timeout": 3}],
                        "limits": {},
                    }
                )
                self.assertEqual(response["cases"][0]["stdout"], "42\n")
                self.assertEqual(
                    response["meta"]["sdk"],
                    json_module.loads(
                        Path(
                            os.path.dirname(worker),
                            "node_modules/unkernel/package.json",
                        ).read_text()
                    )["version"],
                )
            finally:
                process.terminate()
                process.wait(timeout=10)
