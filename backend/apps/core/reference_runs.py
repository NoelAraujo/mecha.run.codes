"""Run a teacher's reference solution on its own queue.

The upload is validated and stored by the web process.  A queued
``ReferenceRun`` row is the contract with the engine's reference worker: it
reads the file and the exercise cases, executes them in the same hardened
container as an official submission and publishes the per-case comparison
back into the same row.  Official ``commits`` rows are never created.
"""

import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from .academic import AcademicView
from .models import ExerciseZipProfile, LegacyExercise, LegacyExerciseCase, ReferenceRun
from .reference_preflight import CASE_CHECK_LIMIT, case_configuration
from .student_preview import accepted_formats
from .teaching import require_teacher
from .teaching_assets import validate_ctest_submission_language
from .zip_views import inspect_exercise_zip

SAFE_NAME = re.compile(r"[\w.+-]+")
REFERENCE_ROOT = "reference-files"


class ReferenceRunInput(serializers.Serializer):
    file = serializers.FileField()


class ReferenceRunData(serializers.ModelSerializer):
    can_cancel = serializers.SerializerMethodField()

    class Meta:
        model = ReferenceRun
        fields = (
            "id",
            "status",
            "filename",
            "language",
            "entry_point",
            "total_cases",
            "checked_cases",
            "correct_cases",
            "score",
            "expected_score",
            "issues",
            "results",
            "error",
            "cancel_requested",
            "can_cancel",
            "created_at",
            "started_at",
            "finished_at",
        )

    def get_can_cancel(self, run) -> bool:
        return run.status in (ReferenceRun.Status.QUEUED, ReferenceRun.Status.RUNNING)


def safe_filename(name: str, extension: str) -> str:
    """Keep the original name only when the container script can consume it."""
    if extension == "zip":
        return "reference.zip"
    basename = Path(name.replace("\\", "/")).name.strip()
    if not basename or not SAFE_NAME.fullmatch(basename):
        raise ValidationError(
            {
                "file": (
                    "O nome do arquivo só pode ter letras, números e . + - _ "
                    "para que o corretor consiga abri-lo."
                )
            }
        )
    return basename


def storage_path(key: str) -> Path:
    root = (Path(settings.RUNCODES_STORAGE_ROOT) / REFERENCE_ROOT).resolve()
    target = (root / key).resolve()
    if not target.is_relative_to(root) or target == root:
        raise Http404
    return target


def validate_upload(upload, exercise):
    """Return ``(extension, filename, language, entry)`` for a valid upload."""
    formats = sorted(
        accepted_formats(exercise),
        key=lambda item: len(item["extension"]),
        reverse=True,
    )
    name = upload.name.lower()
    selected = next(
        (item for item in formats if name.endswith("." + item["extension"])), None
    )
    if selected is None:
        raise ValidationError({"file": "Formato não permitido para este exercício."})
    if upload.size > selected["max_bytes"]:
        raise ValidationError(
            {"file": f"O arquivo excede {selected['max_bytes']} bytes."}
        )
    extension = selected["extension"]
    filename = safe_filename(upload.name, extension)
    language, entry = "", ""
    if extension == "zip":
        project = inspect_exercise_zip(upload, exercise)
        profile = ExerciseZipProfile.objects.filter(
            pk=exercise.real_id if exercise.ghost else exercise.pk
        ).first()
        if profile is None:
            raise ValidationError(
                {"file": "Habilite o projeto ZIP neste exercício antes de executar."}
            )
        language = project.language
        entry = project.sources[0] if project.language == "py" else ""
    return extension, filename, language, entry


def case_snapshot(exercise):
    source = exercise.real_id if exercise.ghost else exercise.pk
    cases = LegacyExerciseCase.objects.filter(exercise_id=source).order_by("id")
    total = cases.count()
    selected = list(cases.values_list("pk", "cputime")[:CASE_CHECK_LIMIT])
    return total, len(selected), case_configuration(selected)


class ReferenceRunView(AcademicView):
    parser_classes = (MultiPartParser,)

    def exercise(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False)
        access = self.access(request, exercise.offering_id)
        require_teacher(access)
        return exercise, access


class ReferenceRuns(ReferenceRunView):
    @extend_schema(responses=ReferenceRunData(many=True))
    def get(self, request, pk):
        exercise, _ = self.exercise(request, pk)
        runs = ReferenceRun.objects.filter(exercise=exercise).order_by("-id")[:20]
        return Response(ReferenceRunData(runs, many=True).data)

    @extend_schema(request=ReferenceRunInput, responses={202: ReferenceRunData})
    def post(self, request, pk):
        exercise, access = self.exercise(request, pk)
        if exercise.type == 1:
            raise ValidationError("O exercício usa avaliação manual.")
        form = ReferenceRunInput(data=request.data)
        form.is_valid(raise_exception=True)
        if len(request.FILES.getlist("file")) != 1:
            raise ValidationError({"file": "Envie um arquivo por vez."})
        current = ReferenceRun.objects.filter(
            exercise=exercise,
            status__in=(ReferenceRun.Status.QUEUED, ReferenceRun.Status.RUNNING),
        ).first()
        if current is not None:
            raise ValidationError(
                {
                    "detail": (
                        "Já existe uma execução de referência em andamento "
                        f"(#{current.pk}). Aguarde o resultado ou cancele."
                    )
                }
            )

        upload = form.validated_data["file"]
        extension, filename, language, entry = validate_upload(upload, exercise)
        source_exercise = exercise.real_id if exercise.ghost else exercise.pk
        try:
            validate_ctest_submission_language(source_exercise, extension, language)
        except ValueError as error:
            raise ValidationError({"file": str(error)}) from error
        upload.seek(0)
        total, checked, issues = case_snapshot(exercise)
        if total == 0:
            raise ValidationError(
                {"file": "Adicione casos de teste antes de executar a referência."}
            )

        key = f"{uuid4().hex}/{filename}"
        destination = storage_path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=destination.parent, delete=False) as staged:
            temporary = Path(staged.name)
            try:
                for chunk in upload.chunks():
                    staged.write(chunk)
                staged.flush()
                temporary.replace(destination)
                with transaction.atomic():
                    run = ReferenceRun.objects.create(
                        exercise=exercise,
                        requested_by=access.email,
                        filename=filename,
                        storage_key=key,
                        language=language,
                        entry_point=entry,
                        total_cases=total,
                        checked_cases=checked,
                        issues=issues,
                    )
            except IntegrityError as error:
                destination.unlink(missing_ok=True)
                raise ValidationError(
                    {
                        "detail": (
                            "Já existe uma execução de referência em andamento "
                            "para este exercício."
                        )
                    }
                ) from error
            except Exception:
                destination.unlink(missing_ok=True)
                raise
            finally:
                temporary.unlink(missing_ok=True)
        return Response(
            ReferenceRunData(run).data,
            status=202,
            headers={"Location": f"{request.path}/{run.pk}"},
        )


class ReferenceRunDetail(ReferenceRunView):
    @extend_schema(responses=ReferenceRunData)
    def get(self, request, pk, run_id):
        exercise, _ = self.exercise(request, pk)
        run = get_object_or_404(ReferenceRun, pk=run_id, exercise=exercise)
        return Response(ReferenceRunData(run).data)


class ReferenceRunCancel(ReferenceRunView):
    @extend_schema(request=None, responses={202: ReferenceRunData})
    @transaction.atomic
    def post(self, request, pk, run_id):
        exercise, _ = self.exercise(request, pk)
        run = get_object_or_404(
            ReferenceRun.objects.select_for_update(), pk=run_id, exercise=exercise
        )
        if run.status not in (
            ReferenceRun.Status.QUEUED,
            ReferenceRun.Status.RUNNING,
        ):
            raise ValidationError("A execução da referência já terminou.")
        run.cancel_requested = True
        if run.status == ReferenceRun.Status.QUEUED:
            run.status = ReferenceRun.Status.CANCELLED
            run.finished_at = timezone.now()
        run.save(update_fields=("cancel_requested", "status", "finished_at"))
        return Response(ReferenceRunData(run).data, status=202)
