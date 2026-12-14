import csv
import logging
from datetime import timedelta
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Max
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from .academic import AcademicView
from .access import OfferingAccess
from .models import (
    LegacyExercise,
    LegacyExerciseCase,
    LegacySubmission,
    LegacyUser,
    TeachingJob,
)
from .submission_files import original_zip_names
from .teaching import require_teacher
from .teaching_archives import ArchiveError, build_submission_archive
from .teaching_assets import (
    CASE_FILES,
    CaseInput,
    ExerciseAssetsView,
    asset_transaction,
    case_root,
    contained,
)
from .teaching_results import reset_submissions

logger = logging.getLogger(__name__)
MAX_REGRADE = 5_000
REGRADE_CHUNK_SIZE = 100
MAX_FILES = 2_000
MAX_BYTES = 250_000_000
MAX_IMPORT_ROWS = 5_000
MAX_IMPORT_BYTES = 5_000_000
IMPORT_CHECKPOINT = 25
EXPORT_CHECKPOINT = 20
RETENTION = timedelta(days=7)
STALE_JOB_SECONDS = 3_600
MAX_JOB_ATTEMPTS = 3


class JobError(Exception):
    pass


def archive_path(job):
    return Path(settings.RUNCODES_STORAGE_ROOT) / "teaching-exports" / f"{job.pk}.zip"


def import_path(key):
    return Path(settings.RUNCODES_STORAGE_ROOT) / "teaching-imports" / key


def download_url(job):
    return f"/api/v1/exercises/{job.exercise_id}/teaching/jobs/{job.pk}/download"


def exercise_submissions(exercise_id):
    return LegacySubmission.objects.filter(exercise_id=exercise_id)


def job_submissions(job):
    return exercise_submissions(job.exercise_id).filter(
        pk__lte=job.through_submission_id
    )


def checkpoint(job, *fields):
    """Persist progress outside the claim transaction so the UI can poll it."""
    job.save(update_fields=(*fields, "updated_at"))


def regrade(job):
    if job.work_ids is None:
        # Select the latest attempt per author once, including a stable tie break.
        ids = list(
            job_submissions(job)
            .order_by("user_email_id", F("commit_time").desc(nulls_last=True), "-id")
            .distinct("user_email_id")
            .values_list("id", flat=True)[: MAX_REGRADE + 1]
        )
        if len(ids) > MAX_REGRADE:
            raise JobError(
                f"O reprocessamento aceita até {MAX_REGRADE} alunos por exercício."
            )
        job.work_ids = ids
        job.total = len(ids)
        checkpoint(job, "work_ids", "total")
    first = job.processed + job.skipped
    batch = job.work_ids[first : first + REGRADE_CHUNK_SIZE]
    accepted = set(reset_submissions(job.exercise_id, batch))
    job.processed += len(accepted)
    job.skipped += len(batch) - len(accepted)
    job.skipped_submissions.extend(item for item in batch if item not in accepted)
    return job.processed + job.skipped == job.total


def retry_ids(job):
    if not job.finished_at:
        return []
    remaining = (job.work_ids or [])[job.processed + job.skipped :]
    return job.skipped_submissions + remaining


def export_records(job):
    if job.work_ids is None:
        records = list(
            job_submissions(job)
            .exclude(aws_key__isnull=True)
            .exclude(aws_key="")
            .only("id", "aws_key")
            .order_by("id")[: MAX_FILES + 1]
        )
        if len(records) > MAX_FILES:
            raise JobError(f"A exportação aceita até {MAX_FILES} arquivos.")
        job.work_ids = [record.id for record in records]
        job.total = len(records)
        checkpoint(job, "work_ids", "total")
        return records
    wanted = {record_id: None for record_id in job.work_ids}
    for record in (
        job_submissions(job)
        .filter(pk__in=wanted)
        .exclude(aws_key__isnull=True)
        .exclude(aws_key="")
        .only("id", "aws_key")
        .order_by("id")
    ):
        wanted[record.id] = record
    return [record for record in wanted.values() if record is not None]


def export(job):
    records = export_records(job)
    final = archive_path(job)
    final.parent.mkdir(exist_ok=True)
    pending = final.with_suffix(".pending")
    start = job.processed
    append = start > 0 and pending.exists()
    if append:
        try:
            with ZipFile(pending) as archive:
                archive.namelist()
        except BadZipFile, OSError:
            append = False
    if not append:
        start = 0
        job.processed = 0
        pending.unlink(missing_ok=True)
    try:

        def progress(index, record, error):
            if error:
                job.item_errors.append({"submission": record.id, "message": error})
            job.processed = index + 1
            if (index + 1) % EXPORT_CHECKPOINT == 0:
                checkpoint(job, "processed", "item_errors")

        build_submission_archive(
            pending,
            Path(settings.RUNCODES_STORAGE_ROOT) / "commits",
            records,
            max_bytes=MAX_BYTES,
            original_names=original_zip_names(
                [item.id for item in records if item.aws_key.lower().endswith(".zip")]
            ),
            start=start,
            append=append,
            skip_missing=True,
            on_item=progress,
        )
        pending.replace(final)
        checkpoint(job, "processed", "item_errors")
    finally:
        pending.unlink(missing_ok=True)


def import_cases(job):
    source = import_path(job.source_key)
    exercise = job.exercise
    if not source.is_file():
        raise JobError("O arquivo de importação não está disponível.")
    with source.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not {"input", "output"} <= set(reader.fieldnames):
            raise JobError("O CSV precisa das colunas input e output.")
        for index, row in enumerate(reader):
            if index < job.processed:
                continue
            try:
                form = CaseInput(
                    data={
                        "input": row.get("input") or "",
                        "output": row.get("output") or "",
                        "seconds": row.get("seconds") or 3,
                        "output_type": row.get("output_type") or 1,
                        "abs_error": row.get("abs_error") or None,
                    }
                )
                form.is_valid(raise_exception=True)
                values = dict(form.validated_data)
                contents = {key: values.pop(key) for key in CASE_FILES}
                input_type = values.pop("input_type", 1)
                with asset_transaction() as changes:
                    case = LegacyExerciseCase.objects.create(
                        exercise=exercise,
                        input_type=input_type,
                        maxmemsize=128,
                        stacksize=16,
                        file_size=1024,
                        last_update=timezone.now(),
                        **values,
                    )
                    for key, filename in CASE_FILES.items():
                        changes.write(
                            contained(case_root(case.pk), filename), [contents[key]]
                        )
            except (ValidationError, ValueError) as error:
                job.item_errors.append({"row": index + 2, "message": str(error)})
            job.processed = index + 1
            if job.processed % IMPORT_CHECKPOINT == 0:
                checkpoint(job, "processed", "item_errors")
    checkpoint(job, "processed", "item_errors")
    return True


def perform(job):
    if job.exercise.removed:
        raise JobError("O exercício foi removido.")
    account = LegacyUser.objects.filter(email=job.requested_by).first()
    if account is None:
        raise JobError("A conta solicitante não está disponível.")
    access = OfferingAccess.for_account(account, job.exercise.offering_id)
    if not access.can_manage_offering():
        raise JobError("A conta solicitante perdeu o acesso à turma.")
    if job.kind == TeachingJob.Kind.REGRADE:
        if not (access.is_admin or access.role == 2) or job.exercise.type == 1:
            raise JobError("O exercício não está disponível para reprocessamento.")
        return regrade(job)
    if job.kind == TeachingJob.Kind.IMPORT:
        return import_cases(job)
    export(job)
    return True


def recover_stale_jobs():
    cutoff = timezone.now() - timedelta(seconds=STALE_JOB_SECONDS)
    for job in TeachingJob.objects.filter(
        status=TeachingJob.Status.RUNNING, updated_at__lt=cutoff
    ):
        if job.attempts >= MAX_JOB_ATTEMPTS:
            job.status = TeachingJob.Status.FAILED
            job.error = "A tarefa foi interrompida e esgotou as tentativas."
            job.finished_at = timezone.now()
            job.save(update_fields=("status", "error", "finished_at", "updated_at"))
        else:
            job.status = TeachingJob.Status.QUEUED
            job.error = "A tarefa anterior foi interrompida; retomando."
            job.save(update_fields=("status", "error", "updated_at"))


def claim_job():
    with transaction.atomic():
        job = (
            TeachingJob.objects.select_for_update(skip_locked=True)
            .filter(status=TeachingJob.Status.QUEUED)
            .order_by("id")
            .first()
        )
        if job is None:
            return None
        job.status = TeachingJob.Status.RUNNING
        job.attempts += 1
        job.save(update_fields=("status", "attempts", "updated_at"))
        return job


def run_next_job():
    recover_stale_jobs()
    job = claim_job()
    if job is None:
        return False
    try:
        finished = perform(job)
    except (JobError, ArchiveError) as error:
        job.status = TeachingJob.Status.FAILED
        job.error = str(error)
    except OSError:
        logger.exception("Teaching job %s could not access storage", job.pk)
        job.status = TeachingJob.Status.FAILED
        job.error = "O armazenamento está indisponível."
    else:
        job.status = (
            TeachingJob.Status.SUCCEEDED if finished else TeachingJob.Status.QUEUED
        )
    if job.status != TeachingJob.Status.QUEUED:
        job.finished_at = timezone.now()
    job.save(
        update_fields=(
            "status",
            "total",
            "processed",
            "skipped",
            "work_ids",
            "skipped_submissions",
            "item_errors",
            "error",
            "finished_at",
            "updated_at",
        )
    )
    return True


def prune_jobs():
    expired = TeachingJob.objects.filter(finished_at__lt=timezone.now() - RETENTION)
    for job in expired.iterator(chunk_size=100):
        final = archive_path(job) if job.kind == TeachingJob.Kind.EXPORT else None
        if final is not None:
            try:
                final.unlink(missing_ok=True)
                final.with_suffix(".pending").unlink(missing_ok=True)
            except OSError:
                logger.exception("Could not remove expired teaching export %s", job.pk)
                continue
        if job.kind == TeachingJob.Kind.IMPORT and job.source_key:
            import_path(job.source_key).unlink(missing_ok=True)
        job.delete()


class JobInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=TeachingJob.Kind.choices)


class JobData(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    retryable = serializers.SerializerMethodField()

    class Meta:
        model = TeachingJob
        fields = (
            "id",
            "kind",
            "status",
            "total",
            "processed",
            "skipped",
            "item_errors",
            "error",
            "created_at",
            "finished_at",
            "download_url",
            "retryable",
        )

    def get_status(self, job) -> str:
        return job.status

    def get_retryable(self, job) -> bool:
        if job.kind == TeachingJob.Kind.REGRADE:
            return job.retry_job_id is None and bool(retry_ids(job))
        return job.status == TeachingJob.Status.FAILED or (
            job.status == TeachingJob.Status.SUCCEEDED and bool(job.item_errors)
        )

    def get_download_url(self, job) -> str | None:
        if (
            job.kind == TeachingJob.Kind.EXPORT
            and job.status == TeachingJob.Status.SUCCEEDED
        ):
            return download_url(job)
        return None


class JobDetailData(JobData):
    skipped_submissions = serializers.ListField(
        child=serializers.IntegerField(), read_only=True
    )

    class Meta(JobData.Meta):
        fields = (*JobData.Meta.fields, "skipped_submissions")


class JobView(AcademicView):
    def exercise(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False)
        access = self.access(request, exercise.offering_id)
        if not access.can_manage_offering():
            raise Http404
        return exercise, access

    def job(self, request, pk, job_id):
        exercise, _ = self.exercise(request, pk)
        return get_object_or_404(TeachingJob, pk=job_id, exercise=exercise)


class TeachingJobs(JobView):
    @extend_schema(responses=JobData(many=True))
    def get(self, request, pk):
        exercise, _ = self.exercise(request, pk)
        jobs = TeachingJob.objects.filter(exercise=exercise).order_by("-id")[:20]
        return Response(JobData(jobs, many=True).data)

    @extend_schema(request=JobInput, responses={202: JobData})
    def post(self, request, pk):
        exercise, access = self.exercise(request, pk)
        data = JobInput(data=request.data)
        data.is_valid(raise_exception=True)
        kind = data.validated_data["kind"]
        if kind == TeachingJob.Kind.IMPORT:
            raise ValidationError("Use a importação de casos para enviar o CSV.")
        if kind == TeachingJob.Kind.REGRADE:
            require_teacher(access)
            if exercise.type == 1:
                raise ValidationError("Este exercício usa avaliação manual.")
        through_id = exercise_submissions(pk).aggregate(latest=Max("id"))["latest"] or 0
        job, _ = TeachingJob.objects.get_or_create(
            exercise=exercise,
            kind=kind,
            status=TeachingJob.Status.QUEUED,
            defaults={
                "requested_by": access.email,
                "through_submission_id": through_id,
            },
        )
        return Response(
            JobData(job).data,
            status=202,
            headers={"Location": f"{request.path}/{job.pk}"},
        )


class CaseImportView(ExerciseAssetsView):
    """Queue a CSV of cases so a large import reports progress and resumes."""

    parser_classes = (MultiPartParser,)

    @extend_schema(request=None, responses={202: JobData})
    def post(self, request, pk):
        with transaction.atomic():
            exercise = self.exercise(request, pk, modifying=True, cases=True)
        if len(request.FILES.getlist("file")) != 1:
            raise ValidationError({"file": "Envie um arquivo por vez."})
        upload = request.FILES["file"]
        if upload.size > MAX_IMPORT_BYTES:
            raise ValidationError(
                {"file": f"O CSV deve ter até {MAX_IMPORT_BYTES // 1_000_000} MB."}
            )
        if not upload.name.lower().endswith(".csv"):
            raise ValidationError({"file": "Envie um arquivo CSV."})
        rows = 0
        header = None
        try:
            for line in upload.read().decode("utf-8-sig").splitlines():
                if not line.strip():
                    continue
                if header is None:
                    header = line
                    if not {"input", "output"} <= set(next(csv.reader([header]), [])):
                        raise ValidationError(
                            {"file": "O CSV precisa das colunas input e output."}
                        )
                    continue
                rows += 1
        except UnicodeDecodeError as error:
            raise ValidationError({"file": "O CSV precisa estar em UTF-8."}) from error
        if rows > MAX_IMPORT_ROWS:
            raise ValidationError(
                {"file": f"O CSV aceita até {MAX_IMPORT_ROWS} casos."}
            )
        if rows == 0:
            raise ValidationError({"file": "O CSV não tem casos."})
        upload.seek(0)
        key = f"{uuid4().hex}.csv"
        target = import_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as destination:
            for chunk in upload.chunks():
                destination.write(chunk)
        try:
            job, created = TeachingJob.objects.get_or_create(
                exercise=exercise,
                kind=TeachingJob.Kind.IMPORT,
                status=TeachingJob.Status.QUEUED,
                defaults={
                    "requested_by": request.user.get_username(),
                    "through_submission_id": 0,
                    "total": rows,
                    "source_key": key,
                },
            )
            if not created:
                target.unlink(missing_ok=True)
                raise ValidationError("Já existe uma importação ativa.")
        except IntegrityError as error:
            target.unlink(missing_ok=True)
            raise ValidationError("Já existe uma importação ativa.") from error
        return Response(
            JobData(job).data,
            status=202,
            headers={"Location": f"/api/v1/exercises/{pk}/teaching/jobs/{job.pk}"},
        )


class TeachingJobDetail(JobView):
    @extend_schema(responses=JobDetailData)
    def get(self, request, pk, job_id):
        return Response(JobDetailData(self.job(request, pk, job_id)).data)


class TeachingJobRetry(JobView):
    @extend_schema(request=None, responses={202: JobData})
    @transaction.atomic
    def post(self, request, pk, job_id):
        exercise, access = self.exercise(request, pk)
        require_teacher(access)
        if exercise.type == 1:
            raise ValidationError("Este exercício usa avaliação manual.")
        job = get_object_or_404(
            TeachingJob.objects.select_for_update(),
            pk=job_id,
            exercise=exercise,
        )
        if job.kind != TeachingJob.Kind.REGRADE:
            if job.status in (
                TeachingJob.Status.QUEUED,
                TeachingJob.Status.RUNNING,
            ):
                raise ValidationError("A tarefa ainda está em andamento.")
            job.status = TeachingJob.Status.QUEUED
            job.error = ""
            job.item_errors = []
            job.finished_at = None
            job.attempts = 0
            job.save(
                update_fields=(
                    "status",
                    "error",
                    "item_errors",
                    "finished_at",
                    "attempts",
                    "updated_at",
                )
            )
            return Response(JobData(job).data, status=202)
        if job.retry_job_id:
            return Response(JobData(job.retry_job).data, status=202)
        ids = retry_ids(job)
        if not ids:
            raise ValidationError("A tarefa não tem entregas para retentar.")
        retry, created = TeachingJob.objects.get_or_create(
            exercise=exercise,
            kind=job.kind,
            status=TeachingJob.Status.QUEUED,
            defaults={
                "requested_by": access.email,
                "through_submission_id": job.through_submission_id,
                "work_ids": ids,
                "total": len(ids),
            },
        )
        if not created and retry.work_ids != ids:
            raise ValidationError(
                "Já existe um reprocessamento ativo para este exercício."
            )
        job.retry_job = retry
        job.save(update_fields=("retry_job", "updated_at"))
        return Response(JobData(retry).data, status=202)


class TeachingJobDownload(JobView):
    @extend_schema(responses={(200, "application/zip"): OpenApiTypes.BINARY})
    def get(self, request, pk, job_id):
        job = self.job(request, pk, job_id)
        if (
            job.kind != TeachingJob.Kind.EXPORT
            or job.status != TeachingJob.Status.SUCCEEDED
        ):
            raise Http404
        try:
            file = archive_path(job).open("rb")
        except FileNotFoundError as error:
            raise Http404 from error
        return FileResponse(file, as_attachment=True, filename=f"exercise-{pk}.zip")
