import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from rcc.engine.workspace import extract_ctest_suite


class CTestSuiteArchiveTests(unittest.TestCase):
    def archive(self, entries: dict[str, bytes]) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as result:
            for name, content in entries.items():
                result.writestr(name, content)
        return buffer.getvalue()

    def test_extracts_cmake_project_with_one_wrapper_folder(self):
        archive_bytes = self.archive(
            {
                "teacher-tests/CMakeLists.txt": b"enable_testing()\n",
                "teacher-tests/tests.cpp": b"int main() {}\n",
            }
        )
        with (
            tempfile.TemporaryDirectory() as temp,
            zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive,
        ):
            destination = Path(temp) / "ctest-suite"
            extract_ctest_suite(archive, str(destination))
            self.assertEqual(
                (destination / "CMakeLists.txt").read_bytes(), b"enable_testing()\n"
            )
            self.assertTrue((destination / "tests.cpp").is_file())

    def test_rejects_path_traversal_and_missing_cmake_entry_point(self):
        cases = (
            {"../outside.txt": b"no", "CMakeLists.txt": b""},
            {"notes.txt": b"no"},
        )
        for entries in cases:
            with (
                self.subTest(entries=entries),
                tempfile.TemporaryDirectory() as temp,
                zipfile.ZipFile(io.BytesIO(self.archive(entries))) as archive,
                self.assertRaises(ValueError),
            ):
                extract_ctest_suite(archive, str(Path(temp) / "out"))


if __name__ == "__main__":
    unittest.main()
