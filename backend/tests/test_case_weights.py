"""Pesos reais configuráveis em casos de teste manuais."""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from apps.core.academic import CaseData
from apps.core.case_groups import MAX_CASE_WEIGHT, case_weight, save_case_weight
from apps.core.models import ExerciseCaseWeight
from apps.core.teaching_assets import CaseInput, CaseListData


class ManualCaseWeightTests(SimpleTestCase):
    def test_case_input_validates_weight_bounds(self):
        field = CaseInput().fields["weight"]
        self.assertEqual(field.run_validation(0), 0)
        self.assertEqual(field.run_validation(1), 1)
        self.assertEqual(field.run_validation(MAX_CASE_WEIGHT), MAX_CASE_WEIGHT)
        for invalid in (-1, MAX_CASE_WEIGHT + 1, "abc"):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                field.run_validation(invalid)

    def test_case_weight_prefers_ctest_group_then_manual_table_then_default_one(self):
        with (
            patch(
                "apps.core.case_groups.case_group",
                return_value={"group": "Basico", "weight": 7},
            ),
            patch("apps.core.case_groups.ExerciseCaseWeight.objects") as mock_weights,
        ):
            self.assertEqual(case_weight(10), 7)
            mock_weights.filter.assert_not_called()

        with (
            patch("apps.core.case_groups.case_group", return_value=None),
            patch("apps.core.case_groups.ExerciseCaseWeight.objects") as mock_weights,
        ):
            mock_weights.filter.return_value.values_list.return_value.first.return_value = 5
            self.assertEqual(case_weight(10), 5)

            mock_weights.filter.return_value.values_list.return_value.first.return_value = None
            self.assertEqual(case_weight(10), 1)

    def test_save_case_weight_deletes_default_one_and_upserts_custom_weight(self):
        with patch("apps.core.case_groups.ExerciseCaseWeight.objects") as mock_weights:
            save_case_weight(15, 1)
            mock_weights.filter.assert_called_once_with(exercise_case_id=15)
            mock_weights.filter.return_value.delete.assert_called_once()

        with patch("apps.core.case_groups.ExerciseCaseWeight.objects") as mock_weights:
            save_case_weight(15, 4)
            mock_weights.update_or_create.assert_called_once_with(
                exercise_case_id=15, defaults={"weight": 4}
            )

    def test_serializers_expose_manual_case_weight(self):
        self.assertEqual(ExerciseCaseWeight._meta.db_table, "exercise_case_weights")
        case = SimpleNamespace(
            pk=9,
            input_type=1,
            output_type=1,
            input=None,
            output=None,
            abs_error=None,
            cputime=3,
            maxmemsize=128,
            stacksize=16,
            file_size=1024,
            show_input=True,
            show_expected_output=True,
            show_user_output=True,
            case_weight=SimpleNamespace(weight=3),
        )
        result = SimpleNamespace(
            exercise_case_id=9,
            status=1,
            cputime="0.01",
            memused=1024,
            output="",
            output_type=1,
            status_message="",
            error="",
        )
        with patch("apps.core.case_groups.case_group", return_value=None):
            self.assertEqual(CaseListData(case).data["weight"], 3)
            self.assertEqual(
                CaseData(result, context={"staff": True, "cases": {9: case}}).data[
                    "weight"
                ],
                3,
            )
