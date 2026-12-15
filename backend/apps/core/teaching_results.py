import csv
from pathlib import Path
from tempfile import SpooledTemporaryFile

from django.conf import settings
from django.db import connection, transaction
from django.http import FileResponse, Http404, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .academic import AcademicView, SubmissionData
from .models import LegacyCaseResult, LegacyExercise, LegacySubmission
from .submission_files import original_zip_names
from .submissions import notify_submission_queued
from .teaching import require_teacher
from .teaching_archives import ArchiveError, build_submission_archive


class TeachingSubmissionData(serializers.ModelSerializer):
    class Meta:
        model = LegacySubmission
        fields = ("id", "user_email_id", "status", "score", "commit_time")


class ExerciseResults(AcademicView):
    def records(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk)
        if not self.access(request, exercise.offering_id).can_manage_offering():
            raise Http404
        return (
            LegacySubmission.objects.filter(exercise=exercise)
            .select_related("user")
            .order_by("-id")
        )

    @extend_schema(responses=TeachingSubmissionData(many=True))
    def get(self, request, pk):
        return Response(
            TeachingSubmissionData(self.records(request, pk)[:100], many=True).data
        )


class CsvRow:
    def write(self, value):
        return value


def result_rows(records):
    writer = csv.writer(CsvRow())
    yield writer.writerow(("submission", "email", "status", "score"))
    for item in records.iterator(chunk_size=500):
        email = item.user_email_id
        if email.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
            email = "'" + email
        yield writer.writerow((item.id, email, item.status, item.score))


class ResultsCsv(ExerciseResults):
    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        return StreamingHttpResponse(
            result_rows(self.records(request, pk)),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="exercise-{pk}.csv"'
            },
        )


class SubmissionsZip(ExerciseResults):
    @extend_schema(responses={(200, "application/zip"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        records = list(
            self.records(request, pk)
            .exclude(aws_key__isnull=True)
            .exclude(aws_key="")[:101]
        )
        if len(records) > 100:
            raise ValidationError("A exportação interativa aceita até 100 entregas.")
        root = (Path(settings.RUNCODES_STORAGE_ROOT) / "commits").resolve()
        temp = SpooledTemporaryFile(max_size=2_000_000)  # noqa: SIM115 - FileResponse owns and closes it.
        try:
            build_submission_archive(
                temp,
                root,
                records,
                max_bytes=25_000_000,
                original_names=original_zip_names(
                    [
                        item.id
                        for item in records
                        if item.aws_key.lower().endswith(".zip")
                    ]
                ),
            )
            temp.seek(0)
        except ArchiveError as error:
            temp.close()
            raise ValidationError(str(error)) from error
        except Exception:
            temp.close()
            raise
        return FileResponse(temp, as_attachment=True, filename=f"exercise-{pk}.zip")


class ManualGrade(serializers.Serializer):
    score = serializers.DecimalField(
        max_digits=4, decimal_places=2, min_value=0, max_value=10
    )


class TeachingGrade(AcademicView):
    @extend_schema(request=ManualGrade, responses=SubmissionData)
    def patch(self, request, pk):
        with transaction.atomic():
            submission = get_object_or_404(
                LegacySubmission.objects.select_related("exercise").select_for_update(
                    of=("self",)
                ),
                pk=pk,
            )
            require_teacher(self.access(request, submission.exercise.offering_id))
            if submission.exercise.type != 1 or submission.status not in (5, 7):
                raise ValidationError(
                    "A nota manual é exclusiva de entregas de avaliação manual."
                )
            form = ManualGrade(data=request.data)
            form.is_valid(raise_exception=True)
            submission.score = form.validated_data["score"]
            submission.status = 5
            submission.save(update_fields=("score", "status"))
        return Response(SubmissionData(submission).data)


class TeachingRequeue(AcademicView):
    @extend_schema(request=None, responses={202: SubmissionData})
    def post(self, request, pk):
        submission = self.submission(request, pk)
        access = self.access(request, submission.exercise.offering_id)
        if not access.can_manage_offering():
            raise Http404
        if submission.exercise.type == 1:
            raise ValidationError("Esta entrega usa avaliação manual.")
        if not reset_submissions(submission.exercise_id, [pk]):
            raise ValidationError("A entrega já está na fila ou em execução.")
        submission.refresh_from_db()
        return Response(SubmissionData(submission).data, status=202)


@transaction.atomic
def reset_submissions(exercise_id, ids):
    if not ids:
        return []
    exercise = LegacyExercise.objects.select_for_update().filter(pk=exercise_id).first()
    if exercise is None or exercise.removed or exercise.type == 1:
        return []
    with connection.cursor() as cursor:
        cursor.execute(
            """UPDATE commits SET status=0, grading_attempts=0, grading_exhausted_at=NULL,
                      compilation_started=NULL, compilation_finished=NULL,
                      compiled=false, compiled_message='', compiled_signal=NULL,
                      compiled_error=NULL, corrects=0, score=0
               WHERE id = ANY(%s) AND status IN (4,5,6,9)
                 AND grading_lease IS NULL
                 AND exercise_id=%s
               RETURNING id""",
            [ids, exercise_id],
        )
        reset_ids = [row[0] for row in cursor.fetchall()]
    LegacyCaseResult.objects.filter(commit_id__in=reset_ids).delete()
    if reset_ids:
        notify_submission_queued(",".join(str(item) for item in reset_ids[:20]))
    return reset_ids
