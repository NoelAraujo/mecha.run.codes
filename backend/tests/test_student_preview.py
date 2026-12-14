from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.core.student_preview import public_examples, read_example, visible_auxiliary


class StudentPreviewTests(SimpleTestCase):
    def test_only_explicitly_public_fields_are_opened(self):
        opened = []
        cases = [
            SimpleNamespace(pk=1, show_input=False, show_expected_output=False),
            SimpleNamespace(pk=2, show_input=True, show_expected_output=False),
            SimpleNamespace(pk=3, show_input=False, show_expected_output=True),
        ]

        def read(case, field):
            opened.append((case.pk, field))
            return f"Public {field}"

        self.assertEqual(
            public_examples(cases, read),
            [{"input": "Public input"}, {"expected_output": "Public output"}],
        )
        self.assertEqual(opened, [(2, "input"), (3, "output")])

    def test_non_text_and_unavailable_examples_do_not_leave_empty_cards(self):
        cases = [SimpleNamespace(pk=1, show_input=True, show_expected_output=True)]
        self.assertEqual(public_examples(cases, lambda case, field: None), [])

    def test_serves_small_utf8_files_and_legacy_values(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            case = SimpleNamespace(
                pk=1, input="Legacy value", input_type=1, output_type=3
            )
            (root / "out").write_text("Looks like text")
            self.assertEqual(read_example(case, "input", root), "Legacy value")
            (root / "in").write_text("Conteúdo do volume")
            self.assertEqual(read_example(case, "input", root), "Conteúdo do volume")
            self.assertIsNone(read_example(case, "output", root))
            (root / "in").write_bytes(b"a" * 4097)
            self.assertIsNone(read_example(case, "input", root))
            (root / "in").write_bytes(b"\xff")
            self.assertIsNone(read_example(case, "input", root))

    def test_auxiliary_material_waits_for_the_exercise_visibility(self):
        files = [
            SimpleNamespace(id=7, path="material.py"),
            SimpleNamespace(id=8, path="casos.zip"),
        ]
        self.assertEqual(visible_auxiliary(files, False), [])
        self.assertEqual(
            visible_auxiliary(files, True),
            [
                {"id": 7, "path": "material.py"},
                {"id": 8, "path": "casos.zip"},
            ],
        )
