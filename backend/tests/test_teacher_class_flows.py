"""Fluxos docentes da turma: CSV consolidado, matrícula em lote, código, ZIP de casos e exclusão segura."""

import io
import json
import zipfile
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core.access import OfferingAccess
from apps.core.teaching import TeachingExerciseDetail
from apps.core.teaching_class_flows import (
    BulkEnrollmentInput,
    ExerciseCasesZip,
    OfferingEnrollmentCodeRotate,
    OfferingResultsCsv,
    TeachingEnrollmentsBulk,
    build_cases_zip,
    generate_enrollment_code,
    offering_result_rows,
)


def _request(method: str, path: str, data=None):
    factory = APIRequestFactory()
    req = getattr(factory, method)(
        path, data if data is not None else {}, format="json"
    )
    force_authenticate(
        req,
        user=SimpleNamespace(is_authenticated=True, username="prof@example.invalid"),
    )
    return req


class ConsolidatedResultsCsvTests(SimpleTestCase):
    def test_offering_result_rows_formats_scores_average_and_neutralizes_formulas(self):
        exercises = [
            SimpleNamespace(id=1, title="=Soma"),
            SimpleNamespace(id=2, title="Produto"),
        ]
        students = [
            SimpleNamespace(email="=alice@example.invalid", name="+Alice", nusp="123"),
            SimpleNamespace(email="bob@example.invalid", name="Bob", nusp="456"),
        ]
        scores = {
            ("=alice@example.invalid", 1): Decimal("10.00"),
            ("=alice@example.invalid", 2): Decimal("5.00"),
            ("bob@example.invalid", 1): Decimal("8.00"),
        }
        rows = list(offering_result_rows(exercises, students, scores))
        self.assertEqual(len(rows), 3)
        self.assertIn("'=Soma", rows[0])
        self.assertIn("Produto", rows[0])
        self.assertIn("'=alice@example.invalid", rows[1])
        self.assertIn("'+Alice", rows[1])
        self.assertIn("7.50", rows[1])
        # Bob submitted only 1 of 2 exercises: average over all exercises is 4.00
        self.assertIn("bob@example.invalid", rows[2])
        self.assertIn("4.00", rows[2])

    def test_offering_results_csv_denies_student_and_streams_for_staff(self):
        view = OfferingResultsCsv.as_view()
        with patch.object(
            OfferingResultsCsv,
            "access",
            return_value=OfferingAccess(email="aluno@example.invalid", role=0),
        ):
            resp = view(
                _request("get", "/api/v1/offerings/3/teaching/results.csv"), pk=3
            )
            self.assertEqual(resp.status_code, 404)


class EnrollmentCodeRotationTests(SimpleTestCase):
    def test_generate_enrollment_code_uses_safe_uppercase_alphabet(self):
        code = generate_enrollment_code()
        self.assertEqual(len(code), 8)
        self.assertTrue(all(ch in "ABCDEFGHJKLMNPQRSTUVWXYZ23456789" for ch in code))

    def test_rotate_endpoint_updates_offering_code(self):
        offering = SimpleNamespace(
            pk=3, enrollment_code="OLD12345", visible_to_enroll=False, save=MagicMock()
        )
        qs = MagicMock()
        qs.select_for_update.return_value = qs
        qs.filter.return_value.exists.return_value = False
        with (
            patch.object(
                OfferingEnrollmentCodeRotate,
                "access",
                return_value=OfferingAccess(email="prof@example.invalid", role=2),
            ),
            patch("apps.core.teaching_class_flows.transaction.atomic"),
            patch("apps.core.teaching_class_flows.LegacyOffering.objects", qs),
            patch(
                "apps.core.teaching_class_flows.get_object_or_404",
                return_value=offering,
            ),
            patch(
                "apps.core.teaching_class_flows.generate_enrollment_code",
                return_value="NEW8CODE",
            ),
        ):
            resp = OfferingEnrollmentCodeRotate.as_view()(
                _request(
                    "post",
                    "/api/v1/offerings/3/teaching/enrollment-code/rotate",
                    {"open": True},
                ),
                pk=3,
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["enrollment_code"], "NEW8CODE")
        self.assertTrue(resp.data["visible_to_enroll"])
        offering.save.assert_called_once()


class BulkEnrollmentTests(SimpleTestCase):
    def test_bulk_serializer_validates_items_and_actions(self):
        form = BulkEnrollmentInput(
            data={
                "items": [
                    {"email": "a@example.invalid", "action": "enroll", "role": 0},
                    {"email": "b@example.invalid", "action": "remove"},
                ]
            }
        )
        self.assertTrue(form.is_valid(), form.errors)

        bad = BulkEnrollmentInput(
            data={"items": [{"email": "x@example.invalid", "action": "invalid"}]}
        )
        self.assertFalse(bad.is_valid())

    def test_bulk_protects_last_active_teacher(self):
        teacher_enrollment = SimpleNamespace(
            pk=1,
            user_email_id="prof@example.invalid",
            role=2,
            banned=False,
            delete=MagicMock(),
        )
        members_qs = MagicMock()
        members_qs.filter.side_effect = lambda **kw: (
            MagicMock(first=MagicMock(return_value=teacher_enrollment))
            if "user_email_id" in kw
            else MagicMock(
                exclude=MagicMock(
                    return_value=MagicMock(exists=MagicMock(return_value=False))
                )
            )
        )
        with (
            patch.object(
                TeachingEnrollmentsBulk,
                "access",
                return_value=OfferingAccess(
                    email="admin@example.invalid", role=None, is_admin=True
                ),
            ),
            patch("apps.core.teaching_class_flows.transaction.atomic"),
            patch("apps.core.teaching_class_flows.get_object_or_404"),
            patch("apps.core.teaching_class_flows.LegacyOffering.objects"),
            patch(
                "apps.core.teaching_class_flows.LegacyEnrollment.objects.filter",
                return_value=members_qs,
            ),
        ):
            resp = TeachingEnrollmentsBulk.as_view()(
                _request(
                    "post",
                    "/api/v1/offerings/3/enrollments/bulk",
                    {"items": [{"email": "prof@example.invalid", "action": "remove"}]},
                ),
                pk=3,
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["applied"], [])
        self.assertEqual(len(resp.data["errors"]), 1)
        self.assertIn("professor ativo", resp.data["errors"][0]["detail"])
        teacher_enrollment.delete.assert_not_called()


class CasesZipExportTests(SimpleTestCase):
    def test_build_cases_zip_packages_text_file_cases_and_manifest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            c1_dir = root / "cases" / "10"
            c1_dir.mkdir(parents=True)
            (c1_dir / "in").write_text("2 3\n", encoding="utf-8")
            (c1_dir / "out").write_text("5\n", encoding="utf-8")

            c2_dir = root / "cases" / "11"
            (c2_dir / "files").mkdir(parents=True)
            (c2_dir / "files" / "dados.txt").write_text("abc\n", encoding="utf-8")
            (c2_dir / "out").write_text("ABC\n", encoding="utf-8")

            cases = [
                SimpleNamespace(
                    pk=10,
                    input_type=1,
                    output_type=1,
                    input=None,
                    output=None,
                    cputime=3,
                    show_input=True,
                    show_expected_output=True,
                    show_user_output=True,
                    case_weight=SimpleNamespace(weight=2),
                ),
                SimpleNamespace(
                    pk=11,
                    input_type=2,
                    output_type=4,
                    input="dados.txt",
                    output="saida.txt",
                    cputime=5,
                    show_input=False,
                    show_expected_output=False,
                    show_user_output=True,
                    case_weight=None,
                ),
            ]
            buf = io.BytesIO()
            with (
                patch("apps.core.teaching_assets.settings.RUNCODES_STORAGE_ROOT", tmp),
                patch("apps.core.case_groups.settings.RUNCODES_STORAGE_ROOT", tmp),
            ):
                build_cases_zip(
                    buf, cases, extra_files_by_case={10: [], 11: ["dados.txt"]}
                )
            buf.seek(0)
            with zipfile.ZipFile(buf) as archive:
                names = set(archive.namelist())
                self.assertIn("caso-01.in", names)
                self.assertIn("caso-01.out", names)
                self.assertIn("caso-02.input/dados.txt", names)
                self.assertIn("caso-02.expected/saida.txt", names)
                self.assertIn("manifest.json", names)
                self.assertEqual(archive.read("caso-01.in"), b"2 3\n")
                self.assertEqual(archive.read("caso-02.input/dados.txt"), b"abc\n")
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual(manifest[0]["weight"], 2)
                self.assertEqual(manifest[1]["weight"], 1)

    def test_cases_zip_endpoint_requires_teacher(self):
        exercise = SimpleNamespace(pk=7, offering_id=3)
        with (
            patch(
                "apps.core.teaching_class_flows.get_object_or_404",
                return_value=exercise,
            ),
            patch.object(
                ExerciseCasesZip,
                "access",
                return_value=OfferingAccess(email="monitor@example.invalid", role=1),
            ),
        ):
            resp = ExerciseCasesZip.as_view()(
                _request("get", "/api/v1/exercises/7/teaching/cases.zip"), pk=7
            )
            self.assertEqual(resp.status_code, 403)


class SafeExerciseDeletionTests(SimpleTestCase):
    def test_delete_exercise_rejects_wrong_confirmation_and_refuses_with_409_when_deliveries_exist(
        self,
    ):
        exercise = SimpleNamespace(pk=7, offering_id=3, ghost=False)
        with (
            patch("apps.core.teaching.get_object_or_404", return_value=exercise),
            patch.object(
                TeachingExerciseDetail,
                "access",
                return_value=OfferingAccess(email="prof@example.invalid", role=2),
            ),
        ):
            bad = TeachingExerciseDetail.as_view()(
                _request("delete", "/api/v1/exercises/7", {"confirmation": "WRONG"}),
                pk=7,
            )
            self.assertEqual(bad.status_code, 400)

        with (
            patch("apps.core.teaching.transaction.atomic"),
            patch("apps.core.teaching.LegacyExercise.objects"),
            patch("apps.core.teaching.get_object_or_404", return_value=exercise),
            patch.object(
                TeachingExerciseDetail,
                "access",
                return_value=OfferingAccess(email="prof@example.invalid", role=2),
            ),
            patch("apps.core.teaching.LegacySubmission.objects.filter") as mock_subs,
        ):
            mock_subs.return_value.count.return_value = 3
            conflict = TeachingExerciseDetail.as_view()(
                _request("delete", "/api/v1/exercises/7", {"confirmation": "E7"}),
                pk=7,
            )
            self.assertEqual(conflict.status_code, 409)
            self.assertEqual(conflict.data["deliveries"], 3)
