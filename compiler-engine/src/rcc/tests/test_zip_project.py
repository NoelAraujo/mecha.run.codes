"""ZIP submissions: which files the container is told to compile or run."""

import asyncio
import os
import shutil
import tempfile
import unicodedata
import unittest
import zipfile
from typing import override
from unittest import mock

from rcc.engine.workspace import (
    copy_source_files,
    create_container_cfg_file,
    download_commit_file,
)
from rcc.model import Commit
from rcc.provider.storage import StorageProvider
from rcc.tests.test_prefetch import RecordingProvider, make_cfg, make_commit


class CopyingStorage(StorageProvider):
    def __init__(self, archive: str) -> None:
        self.archive = archive

    @override
    def fetch_commit_file(self, _commit: Commit, destination: str) -> None:
        shutil.copyfile(self.archive, destination)

    @override
    def fetch_exercise_file(self, _source: str, _destination: str) -> None:
        raise AssertionError("no exercise files expected")


class ProfiledProvider(RecordingProvider):
    def __init__(self, entry_point: str | None, language: str | None) -> None:
        super().__init__()
        self.entry_point = entry_point
        self.language = language

    @override
    async def fetch_zip_profile(
        self, commit: Commit
    ) -> tuple[str | None, str | None, str | None]:
        return self.language, self.entry_point, None


def container_config(
    files: dict[str, str], entry_point: str | None = None, language: str | None = None
):
    """Run the pipeline's workspace steps and return (config text, tree)."""
    with tempfile.TemporaryDirectory() as folder:
        archive = os.path.join(folder, "project.zip")
        with zipfile.ZipFile(archive, "w") as bundle:
            for name, text in files.items():
                bundle.writestr(zipfile.ZipInfo(name), text)
        base = os.path.join(folder, "work")
        os.makedirs(base)
        cfg = make_cfg(base)
        commit = make_commit()
        commit.fname = "project.zip"
        storage = CopyingStorage(archive)

        async def run() -> None:
            await download_commit_file(cfg, storage, commit, base)
            await copy_source_files(
                cfg,
                ProfiledProvider(entry_point, language),
                storage,
                commit,
                base,
                asyncio.Semaphore(1),
            )

        asyncio.run(run())
        create_container_cfg_file(cfg, commit, [], base)
        with open(os.path.join(base, "container.config")) as handle:
            text = handle.read()
        tree = {
            os.path.relpath(os.path.join(root, name), os.path.join(base, "src"))
            for root, _, names in os.walk(os.path.join(base, "src"))
            for name in names
        }
        return text, tree


class ZipProjectTests(unittest.TestCase):
    def test_c_project_without_makefile_compiles_extracted_sources(self):
        text, tree = container_config(
            {
                "app/main.c": "int main(void){return 0;}",
                "app/util.h": "int f(void);",
                "lib/util.c": "int f(void){return 1;}",
            }
        )
        self.assertIn("src_file='app/main.c lib/util.c'", text)
        self.assertNotIn("project.zip", text)
        self.assertIn("lib/util.c", tree)

    def test_explicit_profile_overrides_extensions_of_supporting_files(self):
        text, _ = container_config({"main.c": "", "a.py": "", "b.py": ""}, language="c")
        self.assertIn("src_file='main.c'", text)

    def test_makefile_needs_no_recognized_extension(self):
        text, _ = container_config(
            {"Makefile": "all:", "input.txt": ""}, language="make"
        )
        self.assertIn("src_file='project.zip'", text)

    def test_makefile_is_rejected_when_disabled_for_the_profile(self):
        with self.assertRaisesRegex(ValueError, "Makefile"):
            container_config({"Makefile": "all:", "main.c": ""}, language="c")

    def test_python_project_uses_the_configured_entry_point(self):
        text, _ = container_config(
            {"run/start.py": "import helper", "run/helper.py": "", "LEIAME.txt": ""},
            entry_point="run/start.py",
        )
        self.assertIn("src_file='run/start.py'", text)

    def test_python_project_defaults_to_main_at_the_root(self):
        text, _ = container_config({"main.py": "", "pkg/mod.py": ""})
        self.assertIn("src_file='main.py'", text)

    def test_python_project_without_entry_point_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "ponto de entrada"):
            container_config({"a.py": "", "b.py": ""})

    def test_single_wrapper_folder_is_removed_so_makefile_is_found(self):
        _, tree = container_config(
            {"projeto/Makefile": "all:", "projeto/main.c": "", "__MACOSX/x": ""}
        )
        self.assertIn("Makefile", tree)
        self.assertNotIn("projeto/Makefile", tree)

    def test_source_names_unsafe_for_the_shell_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "nome"):
            container_config({"my file.c": "int main(void){}"})

    def test_header_folders_become_include_flags_for_c(self):
        text, _ = container_config(
            {
                "app/main.c": "",
                "include/util.h": "",
                "include/deep/more.h": "",
                "app/local.h": "",
            }
        )
        self.assertIn("include_flags='-Iapp -Iinclude -Iinclude/deep'", text)

    def test_root_headers_use_the_current_folder(self):
        text, _ = container_config({"main.c": "", "util.h": ""})
        self.assertIn("include_flags='-I.'", text)

    def test_unsafe_header_folder_names_are_not_passed_to_the_compiler(self):
        text, _ = container_config({"main.c": "", "my dir/util.h": "", "ok/a.h": ""})
        self.assertIn("include_flags='-Iok'", text)

    def test_python_and_single_file_submissions_get_no_include_flags(self):
        text, _ = container_config({"main.py": "", "pkg/x.h": ""})
        self.assertIn("include_flags=''", text)

    def test_macos_decomposed_accents_are_extracted_composed(self):
        # Programs open "ação.txt" typed in NFC; Linux treats NFD as another file.
        name = unicodedata.normalize("NFD", "funções/ação.c")
        text, tree = container_config({name: "", "main.c": ""})
        composed = unicodedata.normalize("NFC", name)
        self.assertIn(composed, text)
        self.assertIn(composed, tree)
        self.assertNotIn(name, tree)

    def test_windows_backslash_separators_become_folders(self):
        text, tree = container_config({"p\\src\\main.c": "", "p\\src\\u.h": ""})
        self.assertIn("src_file='src/main.c'", text)
        self.assertIn("include_flags='-Isrc'", text)
        self.assertIn("src/main.c", tree)

    def test_extraction_stops_at_the_expanded_size_limit(self):
        with (
            mock.patch("rcc.engine.workspace.MAX_EXTRACTED_BYTES", 100),
            self.assertRaisesRegex(ValueError, "limite"),
        ):
            container_config({"a.c": "x" * 80, "b.c": "y" * 80})

    def test_extraction_stops_at_the_entry_limit(self):
        with (
            mock.patch("rcc.engine.workspace.MAX_ENTRIES", 2),
            self.assertRaisesRegex(ValueError, "limite"),
        ):
            container_config({"a.c": "", "b.c": "", "c.c": ""})

    def test_makefile_projects_keep_the_makefile_flow(self):
        text, tree = container_config(
            {"p/Makefile": "all:", "p/main.c": "", "p/extra.c": ""}
        )
        self.assertIn("Makefile", tree)
        self.assertIn("src_file='project.zip'", text)

    def test_single_file_submissions_keep_their_name(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg = make_cfg(folder)
            commit = make_commit()
            create_container_cfg_file(cfg, commit, [], folder)
            with open(os.path.join(folder, "container.config")) as handle:
                self.assertIn("src_file='main.c'", handle.read())


if __name__ == "__main__":
    unittest.main()
