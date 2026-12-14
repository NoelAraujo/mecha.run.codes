import posixpath
from time import time

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle

from .academic import AcademicView
from .models import (
    ExerciseZipProfile,
    LegacyAllowedFile,
    LegacyExercise,
    LegacyExerciseAllowedFile,
)
from .teaching import require_teacher
from .zip_projects import (
    LANGUAGES,
    SAFE_SOURCE_PATH,
    ZipRejected,
    inspect_zip,
)


class ZipProfileData(serializers.ModelSerializer):
    class Meta:
        model = ExerciseZipProfile
        fields = ("language", "entry_point")

    def validate(self, attrs):
        entry = attrs.get("entry_point", "").strip()
        if entry:
            interpreted = LANGUAGES.get(attrs["language"], (None, False))[1]
            if (
                not interpreted
                or len(posixpath.normpath(entry).split("/")) > 8
                or not SAFE_SOURCE_PATH.fullmatch(entry)
                or entry.startswith("/")
                or ".." in entry.split("/")
            ):
                raise ValidationError(
                    {
                        "entry_point": "Informe um caminho relativo válido para a linguagem."
                    }
                )
        attrs["entry_point"] = entry
        return attrs


class ZipFileData(serializers.Serializer):
    path = serializers.CharField()
    size = serializers.IntegerField()


class ZipInspectionData(serializers.Serializer):
    root = serializers.CharField()
    files = ZipFileData(many=True)
    sources = serializers.ListField(child=serializers.CharField())


class ZipInspectInput(serializers.Serializer):
    file = serializers.FileField()


class ZipProfileView(AcademicView):
    def exercise(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False, ghost=False)
        return exercise, self.access(request, exercise.offering_id)

    @extend_schema(responses=ZipProfileData)
    def get(self, request, pk):
        exercise, access = self.exercise(request, pk)
        if not access.can_read_offering():
            raise Http404
        profile = get_object_or_404(ExerciseZipProfile, pk=exercise.pk)
        return Response(ZipProfileData(profile).data)

    @extend_schema(request=ZipProfileData, responses=ZipProfileData)
    def put(self, request, pk):
        data = ZipProfileData(data=request.data)
        data.is_valid(raise_exception=True)
        with transaction.atomic():
            exercise = get_object_or_404(
                LegacyExercise.objects.select_for_update(),
                pk=pk,
                removed=False,
                ghost=False,
            )
            require_teacher(self.access(request, exercise.offering_id))
            profile, _ = ExerciseZipProfile.objects.update_or_create(
                exercise=exercise, defaults=data.validated_data
            )
            format = (
                LegacyAllowedFile.objects.filter(extension="zip", available=True)
                .order_by("id")
                .first()
            )
            if format is None:
                raise ValidationError("O formato ZIP não está disponível.")
            if not LegacyExerciseAllowedFile.objects.filter(
                exercise=exercise, allowed_file__extension="zip"
            ).exists():
                LegacyExerciseAllowedFile.objects.create(
                    exercise=exercise, allowed_file=format
                )
        return Response(ZipProfileData(profile).data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        with transaction.atomic():
            exercise = get_object_or_404(
                LegacyExercise.objects.select_for_update(),
                pk=pk,
                removed=False,
                ghost=False,
            )
            require_teacher(self.access(request, exercise.offering_id))
            ExerciseZipProfile.objects.filter(exercise=exercise).delete()
            LegacyExerciseAllowedFile.objects.filter(
                exercise=exercise, allowed_file__extension="zip"
            ).delete()
        return Response(status=204)


def inspect_exercise_zip(file, exercise):
    profile = ExerciseZipProfile.objects.filter(
        pk=exercise.real_id if exercise.ghost else exercise.pk
    ).first()
    allowed = LegacyExerciseAllowedFile.objects.filter(
        exercise=exercise, allowed_file__extension__iexact="zip"
    ).exists()
    if not allowed or profile is None:
        raise ValidationError({"file": "Este exercício não aceita projetos ZIP."})
    try:
        return inspect_zip(file, profile.language, profile.entry_point or None)
    except ZipRejected as error:
        raise ValidationError({"file": str(error)}) from error


class ZipInspectionThrottle(BaseThrottle):
    timer = staticmethod(time)

    def allow_request(self, request, view):
        now = int(self.timer())
        key = f"zip-inspection:{request.user.pk}:{now // 60}"
        self.retry_after = 60 - now % 60
        if cache.add(key, 1, timeout=120):
            return True
        limit = getattr(settings, "RUNCODES_ZIP_INSPECTIONS_PER_MINUTE", 12)
        return cache.incr(key) <= limit

    def wait(self):
        return self.retry_after


class ZipInspectView(AcademicView):
    parser_classes = (MultiPartParser,)
    throttle_classes = (ZipInspectionThrottle,)

    @extend_schema(request=ZipInspectInput, responses=ZipInspectionData)
    def post(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False)
        if not self.access(request, exercise.offering_id).can_read_offering():
            raise Http404
        form = ZipInspectInput(data=request.data)
        form.is_valid(raise_exception=True)
        project = inspect_exercise_zip(form.validated_data["file"], exercise)
        return Response(ZipInspectionData(project).data)
