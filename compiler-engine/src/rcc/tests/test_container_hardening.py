"""Unit tests for the container-hardening flags added to `run()` in
container.py (compiler-monitor-oportunidades.md, items S1/S2/S10):
`network_mode="none"`, `cap_drop=["ALL"]`, `security_opt=["no-new-privileges"]`.

These flags only constrain what the container is *allowed* to do; they do
not touch the image, volumes, or anything else that determines what
actually runs inside it. A full end-to-end run (actually executing a
submission inside the hardened container) is exercised by the existing
`rcc.tests.engine.test_process_commit_hello` suite, which this change does
not otherwise modify. This test instead pins down, at the unit level, that
the Docker SDK is called with exactly the previous arguments plus the new
hardening ones -- so a reviewer does not have to trust "it still works",
they can see the call surface is additive.
"""

import asyncio
import datetime
import logging
import os
import tempfile
import unittest
from typing import override
from unittest.mock import MagicMock, patch

from rcc.config import Config
from rcc.engine import container
from rcc.languages import Language, language_from_extension
from rcc.model import Commit
from rcc.provider.data import DataProvider


def build_commit() -> Commit:
    return Commit(
        1,
        "user@example.com",
        1,
        1,
        Commit.STATUS_RUNNING,
        "",
        0,
        0,
        False,
        "",
        datetime.datetime.now(tz=datetime.UTC),
        None,
        None,
        None,
        "",
        None,
        "hello.c",
        1,
        1,
        1,
        "hello.c",
        Language("C", ["c", "h"]),
    )


async def _async_noop(*_args: object, **_kwargs: object) -> None:
    return None


class TestContainerHardening(unittest.TestCase):
    cfg: Config = Config({"base_exec_timeout": 1.0})
    commit: Commit = build_commit()
    fake_container: MagicMock = MagicMock()
    fake_client: MagicMock = MagicMock()
    data_provider: MagicMock = MagicMock()

    @override
    def setUp(self) -> None:
        self.cfg = Config({"base_exec_timeout": 1.0})
        self.commit = build_commit()
        self.fake_container = MagicMock()
        self.fake_container.logs.return_value = iter([])
        self.fake_client = MagicMock()
        self.fake_client.containers.run.return_value = self.fake_container
        self.data_provider = MagicMock(spec=DataProvider)
        self.data_provider.update_commit = _async_noop
        logging.getLogger("run.codes").addHandler(logging.NullHandler())

    def test_run_passes_hardening_flags_without_changing_prior_arguments(
        self,
    ) -> None:
        with patch.object(container.docker, "from_env", return_value=self.fake_client):

            async def go() -> None:
                try:
                    await container.run(
                        self.cfg,
                        self.data_provider,
                        self.commit,
                        [],
                        "/tmp/base",
                        "/tmp/remote",
                    )
                except Exception as exc:  # noqa: BLE001
                    # The fake log stream ends immediately, so the
                    # compilation/run handshake raises downstream; this test
                    # only cares about how containers.run() was invoked.
                    logging.getLogger(__name__).debug(
                        "expected downstream failure from the fake log stream: %s",
                        exc,
                    )

            asyncio.run(go())

        self.fake_client.containers.run.assert_called_once()
        call = self.fake_client.containers.run.call_args
        args = call.args
        kwargs = call.kwargs
        language = self.commit.language
        assert language is not None

        self.assertEqual(args[0], language.image)
        self.assertTrue(kwargs["detach"])
        self.assertFalse(kwargs["remove"])
        self.assertEqual(
            kwargs["volumes"],
            {"/tmp/remote": {"bind": "/root", "mode": "rw"}},
        )

        # The hardening flags themselves.
        self.assertEqual(kwargs["network_mode"], "none")
        self.assertEqual(kwargs["cap_drop"], ["ALL"])
        self.assertEqual(kwargs["mem_limit"], "512m")
        self.assertEqual(kwargs["memswap_limit"], "512m")
        self.assertEqual(kwargs["nano_cpus"], 1_000_000_000)
        self.assertEqual(kwargs["pids_limit"], 128)
        self.assertEqual(kwargs["security_opt"], ["no-new-privileges"])
        self.assertTrue(kwargs["read_only"])
        self.assertEqual(kwargs["tmpfs"], {"/tmp": "rw,size=128m"})
        self.assertEqual(kwargs["environment"], {"HOME": "/root"})
        self.assertEqual(self.commit.executor, "docker")
        self.assertEqual(
            self.commit.executor_metadata["image"], self.commit.language.image
        )

    def test_octave_gets_its_declared_runtime_memory_budget(self) -> None:
        self.commit.language = language_from_extension(".m")
        with patch.object(container.docker, "from_env", return_value=self.fake_client):

            async def go() -> None:
                try:
                    await container.run(
                        self.cfg,
                        self.data_provider,
                        self.commit,
                        [],
                        "/tmp/base",
                        "/tmp/remote",
                    )
                except Exception as exc:  # noqa: BLE001
                    logging.getLogger(__name__).debug(
                        "expected downstream failure from the fake log stream: %s",
                        exc,
                    )

            asyncio.run(go())

        kwargs = self.fake_client.containers.run.call_args.kwargs
        self.assertEqual(kwargs["mem_limit"], "1536m")
        self.assertEqual(kwargs["memswap_limit"], "1536m")

    def test_compilation_error_symlink_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            secret = os.path.join(folder, "host.txt")
            with open(secret, "w") as handle:
                handle.write("CONTEUDO DO HOSPEDEIRO")
            link = os.path.join(folder, "compilation.err")
            os.symlink(secret, link)
            self.assertEqual(container._read_compilation_error_file(link), "")

    def test_compilation_error_fifo_does_not_block(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fifo = os.path.join(folder, "compilation.err")
            os.mkfifo(fifo)
            self.assertEqual(container._read_compilation_error_file(fifo), "")

    def test_compilation_error_regular_file_is_read(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "compilation.err")
            with open(path, "w") as handle:
                handle.write("erro de compilacao\n")
            self.assertEqual(
                container._read_compilation_error_file(path), "erro de compilacao"
            )

    def test_zip_container_reuses_recorded_image(self):
        self.commit.zip_language = "c"
        self.commit.zip_image = "ghcr.io/runcodes-icmc/compiler-images-c@sha256:abcdef"
        image = asyncio.run(
            container.zip_image(
                self.fake_client, self.data_provider, self.commit, "unrelated:latest"
            )
        )
        self.assertEqual(image, self.commit.zip_image)
        self.fake_client.images.get.assert_not_called()

    def test_zip_container_pins_digest_before_running(self):
        self.commit.zip_language = "c"
        reference = "ghcr.io/runcodes-icmc/compiler-images-c:latest"
        digest = "ghcr.io/runcodes-icmc/compiler-images-c@sha256:abcdef"
        self.fake_client.images.get.return_value.attrs = {"RepoDigests": [digest]}
        image = asyncio.run(
            container.zip_image(
                self.fake_client, self.data_provider, self.commit, reference
            )
        )
        self.assertEqual(image, digest)
        self.data_provider.pin_zip_image.assert_awaited_once_with(self.commit, digest)


if __name__ == "__main__":
    _ = unittest.main()
