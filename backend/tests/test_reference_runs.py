from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest
from django.http import Http404
from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from apps.core.models import ReferenceRun
from apps.core.reference_runs import ReferenceRunData, safe_filename, storage_path


class ReferenceFilenameTests(SimpleTestCase):
    def test_accepts_accented_source_and_rejects_shell_metacharacters(self):
        self.assertEqual(safe_filename("solução.py", "py"), "solução.py")
        self.assertEqual(safe_filename("C:\\fakepath\\main.c", "c"), "main.c")
        self.assertEqual(safe_filename("../fora.c", "c"), "fora.c")
        for name in ("meu arquivo.c", "a;b.c", ""):
            with pytest.raises(ValidationError, match="nome do arquivo"):
                safe_filename(name, "c")

    def test_zip_gets_a_fixed_safe_name(self):
        self.assertEqual(safe_filename("projeto final.zip", "zip"), "reference.zip")

    def test_storage_path_stays_inside_the_reference_root(self):
        target = storage_path("abc/reference.py")
        self.assertTrue(str(target).endswith("abc/reference.py"))
        with pytest.raises(Http404):
            storage_path("../commits/1/main.py")


class ReferenceRunSerializationTests(SimpleTestCase):
    def test_only_active_runs_can_be_cancelled(self):
        serializer = ReferenceRunData()
        for status, expected in (
            (ReferenceRun.Status.QUEUED, True),
            (ReferenceRun.Status.RUNNING, True),
            (ReferenceRun.Status.SUCCEEDED, False),
            (ReferenceRun.Status.FAILED, False),
            (ReferenceRun.Status.CANCELLED, False),
        ):
            run = SimpleNamespace(status=status)
            self.assertEqual(serializer.get_can_cancel(run), expected)

    def test_case_snapshot_counts_and_reports_configuration(self):
        from apps.core import reference_runs

        cases = [
            SimpleNamespace(pk=1, cputime=1),
            SimpleNamespace(pk=2, cputime=0),
        ]

        class Query:
            def order_by(self, _field):
                return self

            def count(self):
                return 2

            def values_list(self, *_fields):
                return [(case.pk, case.cputime) for case in cases]

        class Manager:
            def filter(self, **_kwargs):
                return Query()

        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "1").mkdir()
            (root / "1" / "in").write_text("a")
            (root / "1" / "out").write_text("b")
            (root / "2").mkdir()
            (root / "2" / "in").write_text("a")
            original = reference_runs.LegacyExerciseCase.objects
            original_configuration = reference_runs.case_configuration
            reference_runs.LegacyExerciseCase.objects = Manager()
            reference_runs.case_configuration = lambda selected: original_configuration(
                selected, lambda pk: root / str(pk)
            )
            try:
                total, checked, issues = reference_runs.case_snapshot(
                    SimpleNamespace(ghost=False, pk=7)
                )
            finally:
                reference_runs.LegacyExerciseCase.objects = original
                reference_runs.case_configuration = original_configuration
        self.assertEqual((total, checked), (2, 2))
        self.assertEqual(
            {issue["case_id"] for issue in issues},
            {2},
        )
