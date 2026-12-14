"""Regras de limite de submissões por exercício e contagem de tentativas."""

from dataclasses import dataclass

from django.core.exceptions import ObjectDoesNotExist

from .models import ExerciseSubmissionLimit

MAX_SUBMISSION_LIMIT = 1000


@dataclass(frozen=True)
class SubmissionQuota:
    max_submissions: int | None
    used: int
    remaining: int | None
    exhausted: bool
    can_submit: bool


def submission_quota(
    max_submissions: int | None, used: int, is_open: bool
) -> SubmissionQuota:
    safe_used = max(0, used)
    if max_submissions is None:
        return SubmissionQuota(
            max_submissions=None,
            used=safe_used,
            remaining=None,
            exhausted=False,
            can_submit=bool(is_open),
        )
    remaining = max(0, max_submissions - safe_used)
    exhausted = remaining == 0
    return SubmissionQuota(
        max_submissions=max_submissions,
        used=safe_used,
        remaining=remaining,
        exhausted=exhausted,
        can_submit=bool(is_open) and not exhausted,
    )


def submission_limit_error(max_submissions: int) -> str:
    noun = "tentativa" if max_submissions == 1 else "tentativas"
    return f"Você atingiu o limite de {max_submissions} {noun} para este exercício."


def exercise_submission_limit(exercise) -> int | None:
    """Retorna o limite configurado para o exercício ou ``None`` se ilimitado."""
    if isinstance(exercise, int):
        return (
            ExerciseSubmissionLimit.objects.filter(exercise_id=exercise)
            .values_list("max_submissions", flat=True)
            .first()
        )
    try:
        record = exercise.submission_limit
    except AttributeError, ObjectDoesNotExist:
        return None
    return record.max_submissions if record is not None else None


def save_exercise_submission_limit(exercise, max_submissions: int | None) -> None:
    """Atualiza ou remove o limite do exercício na tabela auxiliar."""
    if max_submissions is None:
        ExerciseSubmissionLimit.objects.filter(exercise=exercise).delete()
        if hasattr(exercise, "_state"):
            exercise._state.fields_cache.pop("submission_limit", None)
        return
    record, _ = ExerciseSubmissionLimit.objects.update_or_create(
        exercise=exercise,
        defaults={"max_submissions": max_submissions},
    )
    if hasattr(exercise, "_state"):
        exercise._state.fields_cache["submission_limit"] = record
