from django.db.models import BooleanField, Case, Q, When
from django.db.models.functions import Now
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from .academic import AcademicView, ExerciseData
from .models import (
    ExerciseZipProfile,
    LegacyCompilationFile,
    LegacyExercise,
    LegacyExerciseAllowedFile,
    LegacyExerciseCase,
    LegacySubmission,
)
from .submission_limits import exercise_submission_limit, submission_quota
from .submissions import COMPILED_MAX_SIZE, MANUAL_MAX_SIZE
from .teaching_assets import (
    CASE_FILES,
    AuxiliaryFileData,
    auxiliary_root,
    case_root,
    contained,
    download_file,
)
from .zip_projects import ZipLimits

EXAMPLE_MAX_BYTES = 4096
EXAMPLE_LIMIT = 10


class ExampleData(serializers.Serializer):
    input = serializers.CharField(required=False)
    expected_output = serializers.CharField(required=False)


class FormatData(serializers.Serializer):
    extension = serializers.CharField()
    max_bytes = serializers.IntegerField()


class StudentViewData(serializers.Serializer):
    exercise = ExerciseData(allow_null=True)
    open_date = serializers.DateTimeField(allow_null=True)
    deadline = serializers.DateTimeField()
    markdown = serializers.BooleanField()
    visible = serializers.BooleanField()
    can_submit = serializers.BooleanField()
    max_submissions = serializers.IntegerField(allow_null=True)
    submissions_used = serializers.IntegerField()
    submissions_remaining = serializers.IntegerField(allow_null=True)
    formats = FormatData(many=True)
    examples = ExampleData(many=True)
    auxiliary = AuxiliaryFileData(many=True)


def visible_auxiliary(records, visible):
    """Anexos auxiliares que o aluno já pode ler.

    Antes da liberação do exercício devolve lista vazia sem consultar o banco.
    Só entram os arquivos auxiliares do exercício (compilation_files): arquivos de
    caso continuam restritos à equipe, mesmo quando o caso é público.
    """
    if not visible:
        return []
    return AuxiliaryFileData(records, many=True).data


def read_example(case, field, root=None):
    if getattr(case, f"{field}_type") == 3:
        return None
    directory = case_root(case.pk) if root is None else root
    try:
        with contained(directory, CASE_FILES[field]).open("rb") as stream:
            data = stream.read(EXAMPLE_MAX_BYTES + 1)
    except FileNotFoundError:
        fallback = getattr(case, field)
        if fallback is None or len(fallback.encode()) > EXAMPLE_MAX_BYTES:
            return None
        return fallback
    if len(data) > EXAMPLE_MAX_BYTES:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def public_examples(cases, read=read_example):
    examples = []
    for case in cases:
        content = {}
        if case.show_input:
            value = read(case, "input")
            if value is not None:
                content["input"] = value
        if case.show_expected_output:
            value = read(case, "output")
            if value is not None:
                content["expected_output"] = value
        if content:
            examples.append(content)
    return examples


def accepted_formats(exercise):
    formats = LegacyExerciseAllowedFile.objects.filter(exercise=exercise).values_list(
        "allowed_file__extension", flat=True
    )
    max_file_size = MANUAL_MAX_SIZE if exercise.type == 1 else COMPILED_MAX_SIZE
    extensions = sorted({name.lower().removeprefix("*.") for name in formats if name})
    choices = [
        {"extension": extension, "max_bytes": max_file_size}
        for extension in extensions
        if extension != "zip" and extension.replace(".", "").isalnum()
    ]
    if (
        "zip" in extensions
        and ExerciseZipProfile.objects.filter(
            pk=exercise.real_id if exercise.ghost else exercise.pk
        ).exists()
    ):
        choices.append({"extension": "zip", "max_bytes": ZipLimits().compressed})
    return choices


class StudentExerciseView(AcademicView):
    # Visão do aluno: mesma janela de liberação usada pela prévia e pelo download.
    def student_exercise(self, request, pk):
        opened = Q(open_date__lt=Now())
        exercises = (
            LegacyExercise.objects.select_related("submission_limit")
            .filter(removed=False)
            .annotate(
                student_visible=Case(
                    When(opened | Q(show_before_opening=True), then=True),
                    default=False,
                    output_field=BooleanField(),
                ),
                student_can_submit=Case(
                    When(opened & Q(deadline__gt=Now()), then=True),
                    default=False,
                    output_field=BooleanField(),
                ),
            )
        )
        exercise = get_object_or_404(exercises, pk=pk)
        access = self.access(request, exercise.offering_id)
        if not access.can_read_offering() or (
            not exercise.student_visible and not access.can_manage_offering()
        ):
            raise Http404
        exercise._student_access = access
        return exercise


class StudentPreviewView(StudentExerciseView):
    @extend_schema(responses=StudentViewData)
    def get(self, request, pk):
        exercise = self.student_exercise(request, pk)
        formats = []
        examples = []
        if exercise.student_visible:
            formats = accepted_formats(exercise)
            source = exercise.real_id if exercise.ghost else exercise.pk
            cases = (
                LegacyExerciseCase.objects.filter(exercise_id=source)
                .filter(Q(show_input=True) | Q(show_expected_output=True))
                .defer("input", "output")
                .order_by("id")[:EXAMPLE_LIMIT]
            )
            examples = public_examples(cases)
        # O material usa o próprio exercício, como no gerenciamento da equipe
        # (TeachingAuxiliaryFiles também filtra por `exercise_id`).
        auxiliary = visible_auxiliary(
            LegacyCompilationFile.objects.filter(exercise=exercise).order_by("id"),
            exercise.student_visible,
        )
        data = ExerciseData(exercise).data
        used = LegacySubmission.objects.filter(
            exercise_id=exercise.pk, user_email_id=exercise._student_access.email
        ).count()
        quota = submission_quota(
            exercise_submission_limit(exercise),
            used=used,
            is_open=exercise.student_can_submit,
        )
        return Response(
            {
                "exercise": data if exercise.student_visible else None,
                "open_date": data["open_date"],
                "deadline": data["deadline"],
                "markdown": bool(exercise.markdown),
                "visible": exercise.student_visible,
                "can_submit": quota.can_submit,
                "max_submissions": quota.max_submissions,
                "submissions_used": quota.used,
                "submissions_remaining": quota.remaining,
                "formats": formats,
                "examples": examples,
                "auxiliary": auxiliary,
            }
        )


class StudentAuxiliaryFileView(StudentExerciseView):
    """Download autenticado do material do professor liberado ao aluno."""

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk, file_id):
        exercise = self.student_exercise(request, pk)
        record = get_object_or_404(LegacyCompilationFile, exercise=exercise, pk=file_id)
        return download_file(auxiliary_root(exercise.pk), record.path)
