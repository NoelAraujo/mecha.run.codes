"""Exercise library: public exercises any authenticated account can browse.

The listing and detail endpoints are read-only for students, monitors and
teachers. Only a teacher of the destination offering may copy an exercise,
and the copy itself reuses the same source rules and asset copier as
``TeachingExerciseSources``.
"""

from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .academic import AcademicView, ExerciseData
from .models import (
    LegacyEnrollment,
    LegacyExercise,
    LegacyExerciseAllowedFile,
    LegacyOffering,
)
from .teaching import AllowedFormatData, available_formats, require_teacher
from .teaching_reuse import ExerciseScheduleInput, available_sources, copy_exercise

MAX_SEARCH = 255
MAX_RESULTS = 100


def public_sources():
    """Exercises published in the library; never ghosts or removed exercises."""
    return (
        LegacyExercise.objects.filter(public=True, removed=False, ghost=False)
        .select_related("offering__course")
        .annotate(case_count=Count("legacyexercisecase"))
        .prefetch_related("legacyexerciseallowedfile_set__allowed_file")
    )


def teachable_offerings(account):
    """Offerings the account may copy into: all for admins, own classes otherwise."""
    if account.type >= 3:
        return LegacyOffering.objects.all()
    return LegacyOffering.objects.filter(
        pk__in=LegacyEnrollment.objects.filter(
            user_email_id=account.email, role=2, banned=False
        ).values("offering_id")
    )


class LibraryOfferingData(serializers.ModelSerializer):
    course = serializers.CharField(source="course.title", read_only=True)

    class Meta:
        model = LegacyOffering
        fields = ("id", "course_id", "course", "year", "term", "classroom")


class PublicExerciseData(serializers.ModelSerializer):
    source_offering = LibraryOfferingData(source="offering", read_only=True)
    formats = serializers.SerializerMethodField()
    case_count = serializers.SerializerMethodField()
    can_copy = serializers.SerializerMethodField()

    class Meta:
        model = LegacyExercise
        fields = (
            "id",
            "title",
            "description",
            "markdown",
            "source_offering",
            "formats",
            "case_count",
            "can_copy",
        )

    @extend_schema_field(AllowedFormatData(many=True))
    def get_formats(self, exercise):
        links = exercise.legacyexerciseallowedfile_set.all()
        files = sorted(
            (link.allowed_file for link in links if link.allowed_file is not None),
            key=lambda item: (item.name, item.id),
        )
        return AllowedFormatData(files, many=True).data

    @extend_schema_field(OpenApiTypes.INT)
    def get_case_count(self, exercise) -> int:
        annotated = getattr(exercise, "case_count", None)
        if annotated is not None:
            return annotated
        return exercise.legacyexercisecase_set.count()

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_can_copy(self, exercise) -> bool:
        return bool(self.context.get("can_copy"))


class PublicExercises(AcademicView):
    def extensions(self, request):
        values = request.query_params.getlist("extension")
        extensions: list[str] = []
        for value in values:
            for item in value.split(","):
                extension = item.strip().lower().removeprefix(".")
                if not extension:
                    continue
                if len(extension) > 20:
                    raise ValidationError({"extension": "Formato inválido."})
                extensions.append(extension)
        return list(dict.fromkeys(extensions))

    def offering_filter(self, request):
        raw = request.query_params.get("offering", "").strip()
        if not raw:
            return None
        try:
            offering_id = int(raw)
        except ValueError as error:
            raise ValidationError({"offering": "Turma inválida."}) from error
        if offering_id < 1:
            raise ValidationError({"offering": "Turma inválida."})
        if not self.access(request, offering_id).can_read_offering():
            raise Http404
        return offering_id

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "search", OpenApiTypes.STR, description="Título ou descrição"
            ),
            OpenApiParameter(
                "extension",
                OpenApiTypes.STR,
                many=True,
                description="Extensão aceita, por exemplo c, cpp ou py",
            ),
            OpenApiParameter(
                "offering",
                OpenApiTypes.INT,
                description="Turma de origem que o usuário pode consultar",
            ),
        ],
        responses=PublicExerciseData(many=True),
    )
    def get(self, request):
        account = self.account(request)
        exercises = public_sources()
        search = request.query_params.get("search", "").strip()
        if len(search) > MAX_SEARCH:
            raise ValidationError("A busca deve ter até 255 caracteres.")
        if search:
            exercises = exercises.filter(
                Q(title__icontains=search) | Q(description__icontains=search)
            )
        extensions = self.extensions(request)
        if extensions:
            exercises = exercises.filter(
                pk__in=LegacyExerciseAllowedFile.objects.filter(
                    allowed_file__extension__in=extensions
                ).values("exercise_id")
            )
        offering_id = self.offering_filter(request)
        if offering_id is not None:
            exercises = exercises.filter(offering_id=offering_id)
        return Response(
            PublicExerciseData(
                exercises.order_by("title", "id")[:MAX_RESULTS],
                many=True,
                context={"can_copy": teachable_offerings(account).exists()},
            ).data
        )


class PublicExerciseDetail(AcademicView):
    @extend_schema(responses=PublicExerciseData)
    def get(self, request, pk):
        account = self.account(request)
        exercise = get_object_or_404(public_sources(), pk=pk)
        return Response(
            PublicExerciseData(
                exercise,
                context={"can_copy": teachable_offerings(account).exists()},
            ).data
        )


class LibraryCopyInput(ExerciseScheduleInput):
    offering_id = serializers.IntegerField(min_value=1)


class PublicExerciseCopy(AcademicView):
    @extend_schema(request=LibraryCopyInput, responses={201: ExerciseData})
    def post(self, request, pk):
        form = LibraryCopyInput(data=request.data)
        form.is_valid(raise_exception=True)
        data = dict(form.validated_data)
        offering_id = data.pop("offering_id")
        access = self.access(request, offering_id)
        require_teacher(access)
        offering = get_object_or_404(LegacyOffering, pk=offering_id)
        exercise = copy_exercise(access, available_sources(access), pk, offering, data)
        return Response(ExerciseData(exercise).data, status=201)


class LibraryFormats(AcademicView):
    @extend_schema(responses=AllowedFormatData(many=True))
    def get(self, request):
        return Response(AllowedFormatData(available_formats(), many=True).data)


class LibraryOfferings(AcademicView):
    @extend_schema(responses=LibraryOfferingData(many=True))
    def get(self, request):
        account = self.account(request)
        offerings = (
            teachable_offerings(account)
            .select_related("course")
            .order_by("-year", "-term", "id")
        )
        return Response(LibraryOfferingData(offerings, many=True).data)
