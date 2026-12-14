"""Bounded, read-only review of untrusted text for teaching staff."""

from pathlib import Path
from zipfile import BadZipFile, ZipFile

from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from .academic import AcademicView
from .models import (
    ExercisePromptReview,
    LegacyExercise,
    LegacySubmission,
)
from .teaching import require_teacher
from .zip_projects import ZipLimits

TEXT_LIMIT = 64 * 1024
SOURCE_SUFFIXES = {
    ".c",
    ".h",
    ".cpp",
    ".cc",
    ".cxx",
    ".hpp",
    ".py",
    ".jl",
    ".go",
    ".f",
    ".f90",
    ".f95",
    ".r",
    ".java",
    ".cs",
    ".rs",
}


class PromptReviewData(serializers.Serializer):
    enabled = serializers.BooleanField(default=False)
    patterns = serializers.ListField(
        child=serializers.CharField(max_length=200, trim_whitespace=False),
        max_length=20,
        default=list,
    )


class PromptMatchData(serializers.Serializer):
    scope = serializers.ChoiceField(choices=("source",))
    rule = serializers.ChoiceField(choices=("literal",))
    matches = serializers.IntegerField()


class PromptReviewResult(serializers.Serializer):
    alerts = PromptMatchData(many=True)
    partial = serializers.BooleanField()


def review_settings(exercise_id):
    saved = ExercisePromptReview.objects.filter(exercise_id=exercise_id).first()
    data = dict(saved.settings) if saved else {}
    if "source" in data:
        data["enabled"] = data.get("enabled", False) and data["source"]
    form = PromptReviewData(data=data)
    form.is_valid(raise_exception=True)
    return form.validated_data


class ExercisePromptReviewView(AcademicView):
    def exercise(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False)
        require_teacher(self.access(request, exercise.offering_id))
        return exercise

    @extend_schema(responses=PromptReviewData)
    def get(self, request, pk):
        self.exercise(request, pk)
        return Response(review_settings(pk))

    @extend_schema(request=PromptReviewData, responses=PromptReviewData)
    def put(self, request, pk):
        exercise = self.exercise(request, pk)
        form = PromptReviewData(data=request.data)
        form.is_valid(raise_exception=True)
        ExercisePromptReview.objects.update_or_create(
            exercise=exercise, defaults={"settings": form.validated_data}
        )
        return Response(form.validated_data)


def source_texts(submission):
    if not submission.aws_key:
        return [], True
    root = (Path(settings.RUNCODES_STORAGE_ROOT) / "commits").resolve()
    path = (root / submission.aws_key).resolve()
    try:
        if not path.is_relative_to(root) or not path.is_file():
            return [], True
        if path.suffix.lower() != ".zip":
            if (
                path.suffix.lower() not in SOURCE_SUFFIXES
                and path.name.lower() != "makefile"
            ):
                return [], True
            with path.open("rb") as stream:
                data = stream.read(TEXT_LIMIT + 1)
            return [_decode(data[:TEXT_LIMIT])], len(data) > TEXT_LIMIT

        limits = ZipLimits()
        if path.stat().st_size > limits.compressed:
            return [], True
        with ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > limits.entries:
                return [], True
            texts = []
            partial = False
            for entry in entries:
                if entry.is_dir():
                    continue
                name = Path(entry.filename)
                if (
                    name.suffix.lower() not in SOURCE_SUFFIXES
                    and name.name.lower() != "makefile"
                ):
                    partial = True
                    continue
                with archive.open(entry) as stream:
                    data = stream.read(TEXT_LIMIT + 1)
                texts.append(_decode(data[:TEXT_LIMIT]))
                partial |= len(data) > TEXT_LIMIT
            return texts, partial
    except (
        OSError,
        BadZipFile,
        RuntimeError,
        UnicodeError,
        NotImplementedError,
        ValueError,
    ):
        return [], True


def _decode(data):
    if b"\x00" in data:
        raise ValueError("Binary content")
    return data.decode("utf-8", errors="replace")


def review_submission(submission, config):
    patterns = config["patterns"]
    if not config["enabled"] or not patterns:
        return {"alerts": [], "partial": False}
    texts, partial = source_texts(submission)
    matches = sum(any(pattern in text for pattern in patterns) for text in texts)
    alerts = (
        [{"scope": "source", "rule": "literal", "matches": matches}] if matches else []
    )
    return {"alerts": alerts, "partial": partial}


class SubmissionPromptReviewView(AcademicView):
    @extend_schema(responses=PromptReviewResult)
    def get(self, request, pk):
        submission = get_object_or_404(
            LegacySubmission.objects.select_related("exercise"), pk=pk
        )
        if not self.access(
            request, submission.exercise.offering_id
        ).can_manage_offering():
            raise Http404
        return Response(
            review_submission(submission, review_settings(submission.exercise_id))
        )
