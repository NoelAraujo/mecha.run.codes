"""Optional executor backed by the unkernel Node worker.

The Python engine keeps the queue, the reservation, the score and the official
publication.  This module only replaces the container call with a local Node
process that runs the submission in an offline Alpine guest.  It is disabled
unless ``RUNCODES_UNKERNEL_ENABLED=1``; the pipeline additionally requires
``RUNCODES_UNKERNEL_STUDENT_CODE=1`` before using it for real submissions.

Security boundary of the worker: it is started with a small allow-listed
environment (no database credentials, no Docker socket), the guest has no
network device, and the toolchain disk is attached as a read-only snapshot.
"""

import asyncio
import json
import os
import shutil
import signal
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from .config import DEFAULT_LOGGER
from .engine.grading import process_test_results_batch
from .engine.workspace import cleanup_tests

if TYPE_CHECKING:
    from .config import Config
    from .model import Commit, TestCase, TestCaseResult
    from .provider.data import DataProvider
    from .provider.storage import StorageProvider

SUPPORTED_EXTENSIONS = {"py": "python", "c": "c", "cpp": "cpp"}
NODE_MAJOR = 24


class UnkernelError(RuntimeError):
    pass


class UnkernelCancelled(UnkernelError):
    pass


class UnkernelUnsupported(UnkernelError):
    pass


def _allowed_environment(home: str, assets: str, worker_home: str) -> dict[str, str]:
    """The worker gets no application, database or Docker credentials."""
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": home,
        "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
        "RUNCODES_UNKERNEL_HOME": worker_home,
        "RUNCODES_UNKERNEL_ASSETS": assets,
        "LANG": "C.UTF-8",
    }


@dataclass
class UnkernelRunner:
    node: str
    worker: str
    worker_home: str
    assets: str
    timeout: float = 180.0
    argv: list[str] | None = None
    socket_path: str | None = None

    @classmethod
    def from_env(cls, timeout: float = 180.0) -> UnkernelRunner | None:
        if os.environ.get("RUNCODES_UNKERNEL_ENABLED") != "1":
            return None
        node = os.environ.get("RUNCODES_UNKERNEL_NODE") or shutil.which("node")
        worker = os.environ.get("RUNCODES_UNKERNEL_WORKER")
        if not node or not worker:
            raise UnkernelError(
                "RUNCODES_UNKERNEL_NODE and RUNCODES_UNKERNEL_WORKER are required"
            )
        worker_home = os.environ.get(
            "RUNCODES_UNKERNEL_WORKER_HOME", "/tmp/runcodes-unkernel-backend"
        )
        assets = os.environ.get("RUNCODES_UNKERNEL_ASSETS", "/opt/runcodes/unkernel")
        return cls(node, worker, worker_home, assets, timeout)

    def node_arguments(self) -> list[str]:
        if self.argv is not None:
            return self.argv
        return [self.node, "--experimental-wasm-jspi", self.worker]

    async def run(self, request: dict[str, object]) -> dict[str, object]:
        if self.socket_path:
            return await self._run_socket(request)
        argv = self.node_arguments()
        process = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(Path(self.worker).resolve().parent),
            env=_allowed_environment("/tmp", self.assets, self.worker_home),
            start_new_session=True,
        )
        payload = json.dumps(request, ensure_ascii=False) + "\n"
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(payload.encode()), timeout=self.timeout
            )
        except TimeoutError as error:
            await self._terminate(process)
            raise UnkernelCancelled("unkernel worker timed out") from error
        except asyncio.CancelledError:
            await self._terminate(process)
            raise
        if process.returncode != 0:
            raise UnkernelError(
                "unkernel worker failed: " + stderr.decode(errors="replace")[-2000:]
            )
        lines = [
            line
            for line in stdout.decode(errors="replace").splitlines()
            if line.strip()
        ]
        if not lines:
            raise UnkernelError("unkernel worker returned no response")
        try:
            response = json.loads(lines[-1])
        except json.JSONDecodeError as error:
            raise UnkernelError("unkernel worker returned invalid JSON") from error
        if not response.get("ok"):
            raise UnkernelError(
                str(response.get("error") or "unkernel execution failed")
            )
        return cast(dict[str, object], response)

    async def _run_socket(self, request: dict[str, object]) -> dict[str, object]:
        payload = json.dumps(request, ensure_ascii=False) + "\n"
        try:
            reader, writer = await asyncio.open_unix_connection(str(self.socket_path))
        except OSError as error:
            raise UnkernelError(
                f"cannot reach the unkernel service: {error}"
            ) from error
        line = b""
        try:
            writer.write(payload.encode())
            await writer.drain()
            try:
                line = await asyncio.wait_for(reader.readline(), timeout=self.timeout)
            except TimeoutError as error:
                raise UnkernelCancelled("unkernel worker timed out") from error
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError, RuntimeError:
                pass
        if not line:
            raise UnkernelCancelled("unkernel worker closed the connection")
        try:
            response = json.loads(line)
        except json.JSONDecodeError as error:
            raise UnkernelError("unkernel worker returned invalid JSON") from error
        if not response.get("ok"):
            message = str(response.get("error") or "unkernel execution failed")
            raise (
                UnkernelCancelled(message)
                if "cancel" in message
                else UnkernelError(message)
            )
        return cast(dict[str, object], response)

    @staticmethod
    async def _terminate(process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError, PermissionError:
            process.kill()
        try:
            await asyncio.wait_for(process.wait(), timeout=10)
        except TimeoutError:
            process.kill()


def source_for(commit: Commit, cfg: Config) -> tuple[str, str]:
    """Return ``(language, relative source path)`` for a single-file submission."""
    extension = commit.zip_language or commit.extension
    language = SUPPORTED_EXTENSIONS.get(str(extension))
    if language is None:
        raise UnkernelUnsupported(f"unkernel does not support {extension!r}")
    sources = commit.src_files or ([commit.fname] if commit.fname else [])
    sources = [name for name in sources if name]
    if len(sources) != 1:
        raise UnkernelUnsupported(
            "unkernel starts with single-file submissions; this one has "
            f"{len(sources)} sources"
        )
    return language, sources[0]


def build_request(
    commit: Commit, cfg: Config, base_dir: str, test_cases: list[TestCase]
) -> dict[str, object]:
    language, relative = source_for(commit, cfg)
    source_path = Path(base_dir) / str(cfg.src_dir) / relative
    if not source_path.is_file():
        raise UnkernelUnsupported(f"source file {relative!r} is missing")
    cases = []
    for case in test_cases:
        stdin_path = Path(base_dir) / f"{case.id}.in"
        try:
            stdin = stdin_path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise UnkernelUnsupported(
                f"case {case.id} has no readable input"
            ) from error
        cases.append({"id": case.id, "input": stdin, "timeout": max(1, case.cpu_time)})
    return {
        "protocol": 1,
        "language": language,
        "source_name": Path(relative).name,
        "source": source_path.read_text(errors="replace"),
        "cases": cases,
        "limits": {
            "memory_mb": 512,
            "output_bytes": 1048576,
            "pids": 64,
        },
    }


def write_case_output(base_dir: str, case_id: int, item: dict[str, object]) -> None:
    stdout = str(item.get("stdout") or "")
    stderr = str(item.get("stderr") or "")
    Path(base_dir, f"{case_id}.output").write_text(stdout)
    Path(base_dir, f"{case_id}.error").write_text(stderr)
    signal = str(item.get("signal") or "")
    seconds = float(item.get("time_ms") or 0) / 1000.0
    Path(base_dir, f"{case_id}.monitor_out").write_text(
        f"signal={signal}\ntime={seconds:.4f}\n"
    )


async def run_tests(
    cfg: Config,
    data_provider: DataProvider,
    storage_provider: StorageProvider,
    commit: Commit,
    test_cases: list[TestCase],
    base_dir: str,
    runner: UnkernelRunner | None = None,
) -> list[TestCaseResult]:
    """Execute the prepared workspace through unkernel and grade its output."""
    from .model import Commit

    runner = runner or UnkernelRunner.from_env()
    if runner is None:
        raise UnkernelError("unkernel executor is disabled")
    request = build_request(commit, cfg, base_dir, test_cases)

    if commit.is_compilable:
        commit.status = Commit.STATUS_COMPILING
        await data_provider.update_commit(commit)
    response = await runner.run(request)
    compile_info = cast(dict[str, object], response.get("compile") or {})
    if commit.is_compilable and not compile_info.get("ok", True):
        commit.status = Commit.STATUS_ERROR
        commit.compiled_error = str(compile_info.get("stderr") or "compilation failed")
        commit.is_compiled = False
        await data_provider.update_commit(commit)
        return []
    if commit.is_compilable:
        commit.status = Commit.STATUS_COMPILED
        commit.is_compiled = True
    commit.status = Commit.STATUS_RUNNING
    await data_provider.update_commit(commit)

    commit.executor = "unkernel"
    commit.executor_metadata = cast(dict[str, object], response.get("meta") or {})
    for item in cast(list[dict[str, object]], response.get("cases") or []):
        write_case_output(base_dir, int(item["id"]), item)
    return await asyncio.to_thread(
        process_test_results_batch, storage_provider, commit, test_cases, base_dir
    )


async def run_with_fallback(
    cfg: Config,
    data_provider: DataProvider,
    storage_provider: StorageProvider,
    commit: Commit,
    test_cases: list[TestCase],
    base_dir: str,
    remote_dir: str,
    docker_run,
    runner: UnkernelRunner | None = None,
) -> list[TestCaseResult]:
    """Try the experimental executor and keep Docker as the safety net."""
    try:
        return await run_tests(
            cfg,
            data_provider,
            storage_provider,
            commit,
            test_cases,
            base_dir,
            runner,
        )
    except Exception as error:  # noqa: BLE001
        log_fallback(error)
        return await docker_run(
            cfg,
            data_provider,
            storage_provider,
            commit,
            test_cases,
            base_dir,
            remote_dir,
        )


def should_use(commit: Commit, cfg: Config) -> bool:
    """The pipeline only opts in for student code with an explicit flag."""
    if os.environ.get("RUNCODES_UNKERNEL_ENABLED") != "1":
        return False
    if os.environ.get("RUNCODES_UNKERNEL_STUDENT_CODE") != "1":
        return False
    allowed = {
        item.strip()
        for item in os.environ.get("RUNCODES_UNKERNEL_LANGUAGES", "py,c").split(",")
        if item.strip()
    }
    if str(commit.zip_language or commit.extension) not in allowed:
        return False
    try:
        source_for(commit, cfg)
    except UnkernelUnsupported:
        return False
    return True


def cleanup(base_dir: str) -> None:
    cleanup_tests(base_dir)


def log_fallback(error: Exception) -> None:
    import logging

    logging.getLogger(DEFAULT_LOGGER).warning(
        "unkernel executor unavailable; keeping the Docker executor: %s", error
    )
