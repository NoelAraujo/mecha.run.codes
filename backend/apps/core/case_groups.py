"""Group metadata and manual weights for exercise test cases."""

import json
from collections.abc import Iterable
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist

from .models import ExerciseCaseWeight, LegacyExerciseCase

CTEST_GROUP_FILENAME = "ctest-group.json"
MAX_CASE_WEIGHT = 100


def case_group(case_id) -> dict | None:
    path = (
        Path(settings.RUNCODES_STORAGE_ROOT)
        / "cases"
        / str(int(case_id))
        / "files"
        / CTEST_GROUP_FILENAME
    )
    try:
        data = json.loads(path.read_bytes())
    except OSError, ValueError:
        return None
    valid = isinstance(data, dict) and isinstance(data.get("group"), str)
    return data if valid and isinstance(data.get("weight"), int) else None


def case_weight(case_id: int) -> int:
    """Return effective case weight: CTest group overrides manual table; default 1."""
    group = case_group(case_id)
    if group:
        return group["weight"]
    stored = (
        ExerciseCaseWeight.objects.filter(exercise_case_id=case_id)
        .values_list("weight", flat=True)
        .first()
    )
    return 1 if stored is None else int(stored)


def resolved_case_weight(case) -> int:
    """Resolve effective weight from a case model (using select_related) or stub."""
    group = case_group(case.pk)
    if group:
        return group["weight"]
    if isinstance(case, LegacyExerciseCase):
        try:
            record = case.case_weight
        except ObjectDoesNotExist:
            return 1
        return int(record.weight)
    record = getattr(case, "case_weight", None)
    return int(record.weight) if record is not None else 1


def case_weights_map(case_ids: Iterable[int]) -> dict[int, int]:
    """Batch-load manual case weights for a set of case IDs."""
    ids = [int(case_id) for case_id in case_ids]
    if not ids:
        return {}
    return dict(
        ExerciseCaseWeight.objects.filter(exercise_case_id__in=ids).values_list(
            "exercise_case_id", "weight"
        )
    )


def save_case_weight(case_id: int, weight: int) -> None:
    """Persist a custom manual case weight; remove row when reset to default 1."""
    if weight == 1:
        ExerciseCaseWeight.objects.filter(exercise_case_id=case_id).delete()
        return
    ExerciseCaseWeight.objects.update_or_create(
        exercise_case_id=case_id,
        defaults={"weight": weight},
    )
