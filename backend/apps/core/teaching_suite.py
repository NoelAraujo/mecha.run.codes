"""One GoogleTest package per exercise, with one weighted case per test group."""

import json

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from .case_groups import CTEST_GROUP_FILENAME, case_group
from .models import LegacyCaseResult, LegacyExerciseCase, LegacyExerciseCaseFile
from .suite_package import prepare_package
from .teaching_assets import (
    CTEST_SUITE_FILENAME,
    ExerciseAssetsView,
    asset_transaction,
    case_root,
    contained,
)

DEFAULT_SECONDS = 30


class TestSuiteUpload(serializers.Serializer):
    file = serializers.FileField()


class GroupWeight(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    weight = serializers.IntegerField(min_value=0, max_value=100)


class TestSuiteWeights(serializers.Serializer):
    groups = GroupWeight(many=True, allow_empty=False, max_length=25)


class TestGroupData(GroupWeight):
    case_id = serializers.IntegerField()
    tests = serializers.IntegerField()


class TestSuiteData(serializers.Serializer):
    groups = TestGroupData(many=True)
    ignored = serializers.ListField(child=serializers.CharField())


def group_cases(exercise) -> dict[str, tuple[LegacyExerciseCase, dict]]:
    """Group name -> (case, group file), in case order."""
    result = {}
    for case in LegacyExerciseCase.objects.filter(exercise=exercise).order_by("id"):
        if group := case_group(case.pk):
            result[group["group"]] = (case, group)
    return result


def suite_response(exercise, ignored=()):
    groups = [
        {
            "case_id": case.pk,
            "name": name,
            "weight": group["weight"],
            "tests": group.get("tests", 0),
        }
        for name, (case, group) in group_cases(exercise).items()
    ]
    return Response({"groups": groups, "ignored": list(ignored)})


def require_some_weight(weights):
    if not any(weights):
        raise ValidationError({"groups": "Pelo menos um grupo precisa valer nota."})


def write_group(changes, case, name, weight, tests):
    content = json.dumps({"group": name, "weight": weight, "tests": tests})
    write_case_file(changes, case, CTEST_GROUP_FILENAME, content.encode())


def write_case_file(changes, case, filename, content):
    target = contained(case_root(case.pk), f"files/{filename}")
    changes.write(target, [content], replace=target.exists())
    if not LegacyExerciseCaseFile.objects.filter(
        exercise_case=case, path=filename
    ).exists():
        LegacyExerciseCaseFile.objects.create(
            exercise_case=case, path=filename, created_at=timezone.now()
        )


def create_group_case(changes, exercise):
    case = LegacyExerciseCase.objects.create(
        exercise=exercise,
        input_type=1,
        output_type=1,
        maxmemsize=128,
        cputime=DEFAULT_SECONDS,
        stacksize=16,
        file_size=1024,
        show_input=False,
        show_expected_output=False,
        show_user_output=False,
        last_update=timezone.now(),
    )
    # The grader fetches an input file for every case.
    for filename in ("in", "out"):
        changes.write(contained(case_root(case.pk), filename), [b""])
    return case


def remove_cases(changes, cases):
    """Delete group cases, refusing to erase history."""
    used = [
        name
        for name, case in cases.items()
        if LegacyCaseResult.objects.filter(exercise_case=case).exists()
    ]
    if used:
        raise ValidationError(
            {"file": f"Já há resultados para os grupos: {', '.join(used)}."}
        )
    for case in cases.values():
        changes.remove(case_root(case.pk))
        LegacyExerciseCaseFile.objects.filter(exercise_case=case).delete()
        case.delete()


class TeachingTestSuite(ExerciseAssetsView):
    parser_classes = (MultiPartParser, JSONParser)

    @extend_schema(responses=TestSuiteData)
    def get(self, request, pk):
        return suite_response(self.exercise(request, pk))

    @extend_schema(request=TestSuiteUpload, responses=TestSuiteData)
    def put(self, request, pk):
        self.exercise(request, pk)
        form = TestSuiteUpload(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            package = prepare_package(form.validated_data["file"])
        except ValueError as error:
            raise ValidationError({"file": str(error)}) from error
        with asset_transaction() as changes:
            exercise = self.exercise(request, pk, modifying=True, cases=True)
            current = group_cases(exercise)
            remove_cases(
                changes,
                {
                    name: case
                    for name, (case, _) in current.items()
                    if name not in package.groups
                },
            )
            require_some_weight(
                current[name][1]["weight"] if name in current else 1
                for name in package.groups
            )
            for name, tests in package.groups.items():
                if name in current:
                    case, group = current[name]
                    weight = group["weight"]
                else:
                    case, weight = create_group_case(changes, exercise), 1
                write_case_file(changes, case, CTEST_SUITE_FILENAME, package.content)
                write_group(changes, case, name, weight, tests)
        return suite_response(exercise, package.ignored)

    @extend_schema(request=TestSuiteWeights, responses=TestSuiteData)
    def patch(self, request, pk):
        self.exercise(request, pk)
        form = TestSuiteWeights(data=request.data)
        form.is_valid(raise_exception=True)
        with asset_transaction() as changes:
            exercise = self.exercise(request, pk, modifying=True, cases=True)
            current = group_cases(exercise)
            weights = {name: group["weight"] for name, (_, group) in current.items()}
            weights.update(
                (row["name"], row["weight"]) for row in form.validated_data["groups"]
            )
            require_some_weight(weights.values())
            for row in form.validated_data["groups"]:
                if row["name"] not in current:
                    raise ValidationError(
                        {"groups": f"Grupo desconhecido: {row['name']}."}
                    )
                case, group = current[row["name"]]
                write_group(
                    changes, case, row["name"], row["weight"], group.get("tests", 0)
                )
        return suite_response(exercise)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        with asset_transaction() as changes:
            exercise = self.exercise(request, pk, modifying=True, cases=True)
            remove_cases(
                changes,
                {name: case for name, (case, _) in group_cases(exercise).items()},
            )
        return Response(status=204)
