import base64
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.core.teaching_assets import (
    CTEST_SUITE_FILENAME,
    CaseBatch,
    CaseInput,
    case_contents,
    ctest_mode_for_cases,
    inspect_ctest_suite,
)


class CaseUploadTests(SimpleTestCase):
    def test_ctest_can_be_used_on_only_some_cases(self):
        self.assertFalse(ctest_mode_for_cases({1, 2}, set()))
        self.assertTrue(ctest_mode_for_cases({1, 2}, {1, 2}))
        self.assertTrue(ctest_mode_for_cases({1, 2}, {1}))

    def test_ctest_requires_cpp_but_standard_exercises_keep_other_languages(self):
        from unittest.mock import patch

        from apps.core.teaching_assets import validate_ctest_submission_language

        with patch("apps.core.teaching_assets.exercise_uses_ctest", return_value=True):
            validate_ctest_submission_language(1, "cpp")
            validate_ctest_submission_language(1, "zip", "cpp")
            for extension, language in (("py", ""), ("zip", "py")):
                with self.subTest(extension=extension), self.assertRaises(ValueError):
                    validate_ctest_submission_language(1, extension, language)
        with patch("apps.core.teaching_assets.exercise_uses_ctest", return_value=False):
            validate_ctest_submission_language(1, "py")

    @staticmethod
    def ctest_zip(files=None):
        from io import BytesIO
        from zipfile import ZIP_DEFLATED, ZipFile

        archive = BytesIO()
        with ZipFile(archive, "w", ZIP_DEFLATED) as zipped:
            for name, contents in (
                files
                or {"CMakeLists.txt": "enable_testing()", "test.cpp": "int main() {}"}
            ).items():
                zipped.writestr(name, contents)
        return archive.getvalue()

    def test_ctest_suite_requires_a_cmake_project_with_cpp_sources(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        upload = SimpleUploadedFile(CTEST_SUITE_FILENAME, self.ctest_zip())
        details = inspect_ctest_suite(upload)
        self.assertEqual(details.filename, CTEST_SUITE_FILENAME)
        self.assertEqual(details.file_count, 2)

    def test_ctest_suite_rejects_traversal_symlinks_and_unexpected_files(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        invalid_archives = (
            self.ctest_zip({"../escape.cpp": "x", "CMakeLists.txt": ""}),
            self.ctest_zip({"CMakeLists.txt": "", "run.sh": "echo unsafe"}),
        )
        for archive in invalid_archives:
            with self.subTest(archive=archive), self.assertRaises(ValueError):
                inspect_ctest_suite(SimpleUploadedFile(CTEST_SUITE_FILENAME, archive))

    def test_ctest_suite_rejects_unsafe_directory_entries_and_normalized_duplicates(
        self,
    ):
        import warnings
        from io import BytesIO
        from zipfile import ZipFile

        from django.core.files.uploadedfile import SimpleUploadedFile

        traversal = BytesIO()
        with ZipFile(traversal, "w") as zipped:
            zipped.writestr("../", "")
            zipped.writestr("CMakeLists.txt", "")
            zipped.writestr("test.cpp", "")
        duplicate = BytesIO()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with ZipFile(duplicate, "w") as zipped:
                zipped.writestr("CMakeLists.txt", "")
                zipped.writestr("test.cpp", "")
                zipped.writestr("test.cpp", "second")
        for archive in (traversal.getvalue(), duplicate.getvalue()):
            with self.subTest(archive=archive), self.assertRaises(ValueError):
                inspect_ctest_suite(SimpleUploadedFile(CTEST_SUITE_FILENAME, archive))

    def test_ctest_suite_measures_stream_size_instead_of_trusting_upload_metadata(self):
        from io import BytesIO
        from unittest.mock import patch

        class UploadWithUnknownSize(BytesIO):
            size = 0

        upload = UploadWithUnknownSize(self.ctest_zip())
        with (
            patch("apps.core.teaching_assets.MAX_CTEST_SUITE_BYTES", 5),
            self.assertRaisesRegex(ValueError, "10 MB"),
        ):
            inspect_ctest_suite(upload)

    def test_ctest_suite_requires_a_root_cmake_file_and_cpp_test(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        for files in (
            {"subdir/CMakeLists.txt": "", "test.cpp": ""},
            {"CMakeLists.txt": "", "README.md": ""},
        ):
            with self.subTest(files=files), self.assertRaises(ValueError):
                inspect_ctest_suite(
                    SimpleUploadedFile(CTEST_SUITE_FILENAME, self.ctest_zip(files))
                )

    def test_file_modes_round_trip_content_and_filenames(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as temporary:
            root = Path(temporary) / "cases" / "9"
            (root / "files").mkdir(parents=True)
            (root / "files" / "entrada.txt").write_text("42\n", encoding="utf-8")
            (root / "out").write_text("84\n", encoding="utf-8")
            case = SimpleNamespace(
                pk=9,
                id=9,
                input_type=2,
                input="entrada.txt",
                output_type=4,
                output="resultado.txt",
                abs_error=None,
                cputime=3,
                maxmemsize=128,
                stacksize=16,
                file_size=1024,
                show_input=False,
                show_expected_output=False,
                show_user_output=False,
            )
            with patch(
                "apps.core.teaching_assets.settings.RUNCODES_STORAGE_ROOT", temporary
            ):
                data = case_contents(case)

        assert data["input_filename"] == "entrada.txt"
        assert data["output_filename"] == "resultado.txt"
        assert base64.b64decode(data["input_base64"]) == b"42\n"
        assert base64.b64decode(data["output_base64"]) == b"84\n"

    def test_file_input_can_be_compared_with_stdout(self):
        contents = b"ma\xc3\xa7\xc3\xa3o\n"
        form = CaseInput(
            data={
                "input_type": 2,
                "input_filename": "entrada.txt",
                "input_base64": base64.b64encode(contents).decode(),
                "output": "maçã\n",
            }
        )
        assert form.is_valid(), form.errors
        assert form.validated_data["input_type"] == 2
        assert form.validated_data["input_filename"] == "entrada.txt"
        assert form.validated_data["input"] == contents
        assert form.validated_data["output"].decode() == "maçã\n"

    def test_stdin_can_be_compared_with_an_expected_text_file(self):
        contents = b"42\n"
        form = CaseInput(
            data={
                "input": "20 22\n",
                "output_type": 4,
                "output_filename": "resultado.txt",
                "output_base64": base64.b64encode(contents).decode(),
            }
        )
        assert form.is_valid(), form.errors
        assert form.validated_data["input_type"] == 1
        assert form.validated_data["output_type"] == 4
        assert form.validated_data["output_filename"] == "resultado.txt"
        assert form.validated_data["output"] == contents

    def test_file_input_and_file_output_are_supported_together(self):
        form = CaseInput(
            data={
                "input_type": 2,
                "input_filename": "entrada.txt",
                "input_base64": base64.b64encode(b"21 21\n").decode(),
                "output_type": 4,
                "output_filename": "resultado.txt",
                "output_base64": base64.b64encode(b"42\n").decode(),
            }
        )
        assert form.is_valid(), form.errors

    def test_file_modes_require_safe_names_and_utf8_text(self):
        base = {
            "input_type": 2,
            "input_filename": "entrada.txt",
            "input_base64": base64.b64encode(b"conteudo\n").decode(),
            "output_type": 4,
            "output_filename": "resultado.txt",
            "output_base64": base64.b64encode(b"ok\n").decode(),
        }
        for patch in (
            {"input_filename": "../segredo.txt"},
            {"output_filename": "subpasta/saida.txt"},
            {"input_base64": base64.b64encode(b"\xff").decode()},
            {"output_base64": base64.b64encode(b"\xff").decode()},
            {"input_filename": ""},
        ):
            with self.subTest(patch=patch):
                assert not CaseInput(data={**base, **patch}).is_valid()

    def test_partial_updates_do_not_require_or_mutate_unchanged_file_names(self):
        case = SimpleNamespace(
            input_type=2,
            input="entrada.txt",
            output_type=4,
            output="resultado.txt",
        )
        form = CaseInput(case, data={"show_input": False}, partial=True)
        assert form.is_valid(), form.errors
        assert "input_filename" not in form.validated_data
        assert "output_filename" not in form.validated_data

        renamed = CaseInput(case, data={"input_filename": "outro.txt"}, partial=True)
        assert not renamed.is_valid()

    def test_binary_output_is_decoded_without_changing_bytes(self):
        expected = b"\x00\xff\n"
        form = CaseInput(
            data={
                "input": "  \n",
                "output_type": 3,
                "output_base64": base64.b64encode(expected).decode(),
            }
        )
        assert form.is_valid(), form.errors
        assert form.validated_data["input"] == b"  \n"
        assert form.validated_data["output"] == expected

    def test_numeric_output_uses_only_finite_tolerance(self):
        payload = {"input": "", "output": "12.5\n", "output_type": 2}
        form = CaseInput(data={**payload, "abs_error": 0.01})
        assert form.is_valid(), form.errors
        assert form.validated_data["abs_error"] == 0.01
        for invalid in ["NaN", "-1", "+Infinity"]:
            with self.subTest(invalid=invalid):
                assert not CaseInput(data={**payload, "abs_error": invalid}).is_valid()

    def test_ambiguous_or_invalid_binary_data_is_rejected(self):
        for payload in [
            {"input": "", "output": "", "output_type": 3},
            {"input": "", "output": "", "output_base64": "AA==", "output_type": 3},
            {"input": "", "output_base64": "abc!", "output_type": 3},
        ]:
            with self.subTest(payload=payload):
                assert not CaseInput(data=payload).is_valid()

    def test_batch_limit_counts_decoded_utf8_and_binary_bytes(self):
        row = {"input": "", "output": "é" * 100_000}
        assert not CaseBatch(data={"cases": [row] * 6}).is_valid()


class AssetTransactionTests(SimpleTestCase):
    def test_file_changes_are_reverted_if_the_database_write_fails(self):
        from contextlib import nullcontext
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from apps.core.teaching_assets import asset_transaction

        with (
            TemporaryDirectory() as temporary,
            patch(
                "apps.core.teaching_assets.transaction.atomic",
                return_value=nullcontext(),
            ),
        ):
            storage = Path(temporary)
            edited = storage / "existing.txt"
            edited.write_bytes(b"original")
            removed = storage / "removed.txt"
            removed.write_bytes(b"keep")
            created = storage / "created.txt"
            with self.assertRaises(RuntimeError), asset_transaction() as changes:
                changes.write(edited, [b"temporary"], replace=True)
                changes.remove(removed)
                changes.write(created, [b"temporary"])
                raise RuntimeError("rollback")
            assert edited.read_bytes() == b"original"
            assert removed.read_bytes() == b"keep"
            assert not created.exists()
            assert {item.name for item in storage.iterdir()} == {
                edited.name,
                removed.name,
            }
