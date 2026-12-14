from hashlib import sha256
from os import fsync
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.conf import settings
from django.db import connection, transaction
from django.db.models.functions import Now
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from .academic import AcademicView, SubmissionData
from .models import (
    LegacyExercise,
    LegacyExerciseAllowedFile,
    LegacySubmission,
)
from .submission_limits import (
    exercise_submission_limit,
    submission_limit_error,
)
from .teaching_assets import validate_ctest_submission_language
from .zip_projects import ZipLimits
from .zip_views import inspect_exercise_zip

COMPILED_MAX_SIZE = 1_000_000
MANUAL_MAX_SIZE = 5_000_000


class UploadData(serializers.Serializer):
    file = serializers.FileField()
    attempt = serializers.UUIDField()


class UploadConflict(APIException):
    status_code = 409
    default_detail = "Esta tentativa já foi usada com outro arquivo."


def lock_attempt(token):
    with connection.cursor() as cursor:
        lock_id = int.from_bytes(bytes.fromhex(token)[:8], "big", signed=True)
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_id])


def lock_student_exercise(exercise_id: int, email: str) -> None:
    digest = sha256(f"limit:{exercise_id}:{email}".encode()).digest()
    lock_id = int.from_bytes(digest[:8], "big", signed=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_id])


SUBMISSIONS_NOTIFY_CHANNEL = "runcodes_submissions"


def notify_submission_queued(payload: str) -> None:
    """Wake grading workers via PostgreSQL NOTIFY once the transaction commits."""
    if connection.vendor != "postgresql":
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_notify(%s, %s)",
            [SUBMISSIONS_NOTIFY_CHANNEL, payload],
        )


def enforce_submission_limit(exercise_id: int, email: str) -> None:
    limit = exercise_submission_limit(exercise_id)
    if limit is None:
        return
    used = LegacySubmission.objects.filter(
        exercise_id=exercise_id, user_email_id=email
    ).count()
    if used >= limit:
        raise ValidationError(
            {"file": submission_limit_error(limit)},
            code="submission_limit_reached",
        )


class UploadView(AcademicView):
    parser_classes = (MultiPartParser,)

    @extend_schema(
        request=UploadData, responses={200: SubmissionData, 201: SubmissionData}
    )
    def post(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False)
        access = self.access(request, exercise.offering_id)
        if not access.can_read_offering():
            raise Http404

        form = UploadData(data=request.data)
        form.is_valid(raise_exception=True)
        upload = form.validated_data["file"]
        name = upload.name.lower()
        is_zip = name.endswith(".zip")
        max_size = MANUAL_MAX_SIZE if exercise.type == 1 else COMPILED_MAX_SIZE
        if len(request.FILES.getlist("file")) != 1 or (
            upload.size > max_size and not is_zip
        ):
            raise ValidationError(
                {"file": f"Envie um arquivo de até {max_size // 1_000_000} MB."}
            )

        allowed = LegacyExerciseAllowedFile.objects.filter(exercise_id=pk).values_list(
            "allowed_file__extension", flat=True
        )
        extensions = sorted(
            (e.lower().removeprefix("*.") for e in allowed if e), key=len, reverse=True
        )
        extension = next((e for e in extensions if name.endswith(f".{e}")), "")
        if is_zip and upload.size > ZipLimits().compressed:
            raise ValidationError({"file": "O ZIP compactado passa de 5 MB."})
        if not is_zip and (not extension or not extension.replace(".", "").isalnum()):
            raise ValidationError(
                {"file": "Formato não permitido para este exercício."}
            )
        if is_zip:
            extension = "zip"

        source_exercise_id = exercise.real_id if exercise.ghost else exercise.pk
        if extension != "zip":
            try:
                validate_ctest_submission_language(source_exercise_id, extension)
            except ValueError as error:
                raise ValidationError({"file": str(error)}) from error

        token = sha256(
            f"{pk}:{access.email}:{form.validated_data['attempt']}".encode()
        ).hexdigest()[:32]
        root = Path(settings.RUNCODES_STORAGE_ROOT) / "commits"
        folder = root / "web"
        folder.mkdir(parents=True, exist_ok=True)
        digest = sha256()
        with NamedTemporaryFile(dir=folder, prefix=".pending-", delete=False) as staged:
            temporary = Path(staged.name)
            try:
                for chunk in upload.chunks():
                    digest.update(chunk)
                    staged.write(chunk)
                staged.flush()
                key = f"web/{token}-{digest.hexdigest()}.{extension}"
                target = root / key

                fsync(staged.fileno())
                # The row becomes visible to the engine only after the file is published.
                with transaction.atomic():
                    lock_student_exercise(pk, access.email)
                    lock_attempt(token)
                    previous = LegacySubmission.objects.filter(
                        user_email_id=access.email, exercise_id=pk, hash=token
                    ).first()
                    if previous:
                        if previous.aws_key != key:
                            raise UploadConflict
                        return Response(SubmissionData(previous).data)
                    if not LegacyExercise.objects.filter(
                        pk=pk, removed=False, open_date__lt=Now(), deadline__gt=Now()
                    ).exists():
                        raise ValidationError(
                            {"file": "Este exercício está fechado para entregas."}
                        )
                    enforce_submission_limit(pk, access.email)
                    if is_zip:
                        profile_exercise = (
                            exercise.real_id if exercise.ghost else exercise.pk
                        )
                        get_object_or_404(
                            LegacyExercise.objects.select_for_update(),
                            pk=profile_exercise,
                        )
                        with temporary.open("rb") as archive:
                            project = inspect_exercise_zip(archive, exercise)
                        try:
                            validate_ctest_submission_language(
                                source_exercise_id, extension, project.language
                            )
                        except ValueError as error:
                            raise ValidationError({"file": str(error)}) from error
                    temporary.replace(target)
                    submission = LegacySubmission.objects.create(
                        user_email_id=access.email,
                        exercise_id=pk,
                        commit_time=Now(),
                        status=7 if exercise.type == 1 else 0,
                        corrects=0,
                        score=0,
                        aws_key=key,
                        hash=token,
                    )
                    if is_zip:
                        entry = project.sources[0] if project.language == "py" else ""
                        with connection.cursor() as cursor:
                            cursor.execute(
                                """INSERT INTO zip_submission_profiles
                                   (submission_id, language, entry_point, original_filename)
                                   VALUES (%s, %s, %s, %s)""",
                                [submission.pk, project.language, entry, upload.name],
                            )
                    if exercise.type != 1:
                        notify_submission_queued(str(submission.pk))
                submission.refresh_from_db()
                return Response(SubmissionData(submission).data, status=201)
            finally:
                temporary.unlink(missing_ok=True)
