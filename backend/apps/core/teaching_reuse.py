from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .academic import AcademicView, ExerciseData
from .case_groups import case_weights_map, save_case_weight
from .models import (
    ExerciseSubmissionLimit,
    ExerciseZipProfile,
    LegacyCompilationFile,
    LegacyEnrollment,
    LegacyExercise,
    LegacyExerciseAllowedFile,
    LegacyExerciseCase,
    LegacyExerciseCaseFile,
    LegacyOffering,
)
from .teaching import require_teacher
from .teaching_assets import (
    CASE_FILES,
    asset_transaction,
    auxiliary_root,
    case_root,
    contained,
)

MAX_CASES = 100
MAX_ATTACHMENTS = 200
MAX_BYTES = 25_000_000
CASE_ATTRIBUTES = (
    "input",
    "output",
    "input_type",
    "output_type",
    "show_input",
    "show_expected_output",
    "show_user_output",
    "maxmemsize",
    "cputime",
    "stacksize",
    "file_size",
    "abs_error",
    "input_md5",
    "output_md5",
)


class ExerciseScheduleInput(serializers.Serializer):
    """Opening window applied to a copied exercise."""

    open_date = serializers.DateTimeField()
    deadline = serializers.DateTimeField()
    show_before_opening = serializers.BooleanField(default=False)

    def validate(self, attrs):
        if attrs["open_date"] >= attrs["deadline"]:
            raise ValidationError("A abertura deve anteceder o prazo.")
        return attrs


class ExerciseCopyInput(ExerciseScheduleInput):
    source_id = serializers.IntegerField(min_value=1)


class ExerciseAssetsCopy:
    def __init__(self, changes):
        self.changes = changes
        self.remaining_bytes = MAX_BYTES
        self.attachments = 0

    def chunks(self, source, inline):
        if inline is not None and not source.exists():
            self.remaining_bytes -= len(inline)
            if self.remaining_bytes < 0:
                raise ValidationError("A cópia aceita até 25 MB de arquivos.")
            yield inline
            return
        if not source.is_file():
            raise ValidationError(
                "Há arquivos do exercício fora do armazenamento local."
            )
        with source.open("rb") as file:
            while chunk := file.read(64 * 1024):
                self.remaining_bytes -= len(chunk)
                if self.remaining_bytes < 0:
                    raise ValidationError("A cópia aceita até 25 MB de arquivos.")
                yield chunk

    def copy_attachment(self, name, source, target):
        self.attachments += 1
        if self.attachments > MAX_ATTACHMENTS:
            raise ValidationError("A cópia aceita até 200 arquivos auxiliares.")
        self.changes.write(
            contained(target, name), self.chunks(contained(source, name), None)
        )

    def copy(self, original, exercise):
        cases = list(
            LegacyExerciseCase.objects.filter(exercise=original).order_by("id")[
                : MAX_CASES + 1
            ]
        )
        if len(cases) > MAX_CASES:
            raise ValidationError("A cópia aceita até 100 casos de teste.")
        weights = case_weights_map(case.pk for case in cases)
        for case in cases:
            copied = LegacyExerciseCase.objects.create(
                exercise=exercise,
                last_update=timezone.now(),
                **{name: getattr(case, name) for name in CASE_ATTRIBUTES},
            )
            if case.pk in weights:
                save_case_weight(copied.pk, weights[case.pk])
            source = case_root(case.pk)
            target = case_root(copied.pk)
            for field, filename in CASE_FILES.items():
                content = getattr(case, field)
                inline = (
                    content.encode()
                    if content is not None
                    and (field != "output" or case.output_type != 3)
                    else None
                )
                self.changes.write(
                    target / filename, self.chunks(contained(source, filename), inline)
                )
            files = LegacyExerciseCaseFile.objects.filter(exercise_case=case).order_by(
                "id"
            )[: MAX_ATTACHMENTS + 1]
            for item in files:
                self.copy_attachment(item.path, source / "files", target / "files")
                LegacyExerciseCaseFile.objects.create(
                    exercise_case=copied, path=item.path, created_at=timezone.now()
                )

        files = LegacyCompilationFile.objects.filter(exercise=original).order_by("id")[
            : MAX_ATTACHMENTS + 1
        ]
        for item in files:
            self.copy_attachment(
                item.path, auxiliary_root(original.pk), auxiliary_root(exercise.pk)
            )
            LegacyCompilationFile.objects.create(exercise=exercise, path=item.path)


def available_sources(access):
    """Exercises a teacher may copy: public ones and those from their classes."""
    exercises = LegacyExercise.objects.filter(removed=False, ghost=False)
    if not access.is_admin:
        teaching = LegacyEnrollment.objects.filter(
            user_email_id=access.email, role=2, banned=False
        )
        exercises = exercises.filter(
            Q(public=True) | Q(offering_id__in=teaching.values("offering_id"))
        )
    return exercises


def copy_exercise(access, sources, source_id, offering, schedule):
    """Copy one allowed source and its assets into a teacher's offering.

    The source must be one of ``sources``, the queryset built by
    :func:`available_sources`; callers check the destination with
    ``require_teacher`` before calling this.
    """
    with asset_transaction() as changes:
        original = get_object_or_404(sources.select_for_update(), pk=source_id)
        exercise = LegacyExercise.objects.create(
            offering=offering,
            user_email=access.email,
            title=original.title,
            description=original.description,
            type=original.type,
            markdown=original.markdown,
            removed=False,
            ghost=False,
            public=False,
            **schedule,
        )
        allowed_files = LegacyExerciseAllowedFile.objects.filter(
            exercise=original, allowed_file__isnull=False
        ).values_list("allowed_file_id", flat=True)
        LegacyExerciseAllowedFile.objects.bulk_create(
            LegacyExerciseAllowedFile(exercise=exercise, allowed_file_id=file)
            for file in allowed_files
        )
        profile = ExerciseZipProfile.objects.filter(exercise=original).first()
        if profile:
            ExerciseZipProfile.objects.create(
                exercise=exercise,
                language=profile.language,
                entry_point=profile.entry_point,
            )
        limit = ExerciseSubmissionLimit.objects.filter(exercise=original).first()
        if limit:
            ExerciseSubmissionLimit.objects.create(
                exercise=exercise,
                max_submissions=limit.max_submissions,
            )
        ExerciseAssetsCopy(changes).copy(original, exercise)
    return exercise


class TeachingExerciseSources(AcademicView):
    def sources(self, request, pk):
        access = self.access(request, pk)
        require_teacher(access)
        return access, available_sources(access)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "search", OpenApiTypes.STR, description="Título do exercício"
            )
        ],
        responses=ExerciseData(many=True),
    )
    def get(self, request, pk):
        _, sources = self.sources(request, pk)
        search = request.query_params.get("search", "").strip()
        if len(search) > 255:
            raise ValidationError("A busca deve ter até 255 caracteres.")
        return Response(
            ExerciseData(
                sources.select_related("submission_limit")
                .filter(title__icontains=search)
                .order_by("title", "id")[:100],
                many=True,
            ).data
        )

    @extend_schema(request=ExerciseCopyInput, responses={201: ExerciseData})
    def post(self, request, pk):
        access, sources = self.sources(request, pk)
        form = ExerciseCopyInput(data=request.data)
        form.is_valid(raise_exception=True)
        data = dict(form.validated_data)
        source_id = data.pop("source_id")
        offering = get_object_or_404(LegacyOffering, pk=pk)
        exercise = copy_exercise(access, sources, source_id, offering, data)
        return Response(ExerciseData(exercise).data, status=201)
