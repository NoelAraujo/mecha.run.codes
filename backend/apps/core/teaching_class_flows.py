"""Fluxos docentes da turma: CSV consolidado, matrícula em lote, código e ZIP de casos."""

from __future__ import annotations

import csv
import json
import secrets
import zipfile
from decimal import Decimal
from tempfile import SpooledTemporaryFile

from django.db import transaction
from django.db.models import Max
from django.http import FileResponse, Http404, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .academic import AcademicView
from .case_groups import resolved_case_weight
from .models import (
    LegacyEnrollment,
    LegacyExercise,
    LegacyExerciseCase,
    LegacyExerciseCaseFile,
    LegacyOffering,
    LegacySubmission,
    LegacyUser,
)
from .teaching import require_teacher
from .teaching_assets import (
    CASE_FILES,
    RESERVED_CASE_FILENAMES,
    case_root,
    contained,
)

ENROLLMENT_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ENROLLMENT_CODE_LENGTH = 8
MAX_CASES_ZIP_BYTES = 25_000_000


class _CsvRow:
    def write(self, value):
        return value


def _safe_csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + text
    return text


def offering_result_rows(exercises, students, best_scores: dict[tuple[str, int], Decimal]):
    """Yield sanitized CSV rows for a class grade sheet."""
    writer = csv.writer(_CsvRow())
    header = [
        "email",
        "name",
        "identifier",
        *(_safe_csv_cell(exercise.title) for exercise in exercises),
        "average",
    ]
    yield writer.writerow(header)

    exercise_count = len(exercises)
    for student in students:
        identifier = getattr(student, "identifier", None) or getattr(student, "nusp", None) or ""
        total = Decimal("0.00")
        cells = [
            _safe_csv_cell(student.email),
            _safe_csv_cell(student.name),
            _safe_csv_cell(identifier),
        ]
        for exercise in exercises:
            score = best_scores.get((student.email, exercise.id))
            if score is None:
                cells.append("")
            else:
                dec = Decimal(score)
                total += dec
                cells.append(f"{dec:.2f}")
        average = f"{(total / exercise_count):.2f}" if exercise_count else ""
        cells.append(average)
        yield writer.writerow(cells)


class OfferingResultsCsv(AcademicView):
    """Exporta planilha consolidada de notas da turma (melhor nota por exercício)."""

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        if not self.access(request, pk).can_manage_offering():
            raise Http404
        get_object_or_404(LegacyOffering, pk=pk)
        exercises = list(
            LegacyExercise.objects.filter(offering_id=pk, removed=False)
            .only("id", "title")
            .order_by("deadline", "id")
        )
        student_ids = list(
            LegacyEnrollment.objects.filter(offering_id=pk, role=0, banned=False)
            .order_by("user_id")
            .values_list("user_id", flat=True)
        )
        students = list(
            LegacyUser.objects.filter(id__in=student_ids)
            .only("id", "email", "name", "identifier")
            .order_by("name", "email")
        )
        email_by_id = {student.id: student.email for student in students}
        exercise_ids = [exercise.id for exercise in exercises]
        best_scores: dict[tuple[str, int], Decimal] = {}
        if exercise_ids and student_ids:
            aggregates = (
                LegacySubmission.objects.filter(
                    exercise_id__in=exercise_ids,
                    user_id__in=student_ids,
                    score__isnull=False,
                )
                .values("user_id", "exercise_id")
                .annotate(best=Max("score"))
            )
            for row in aggregates:
                email = email_by_id.get(row["user_id"])
                if row["best"] is not None and email is not None:
                    best_scores[(email, row["exercise_id"])] = Decimal(row["best"])
        return StreamingHttpResponse(
            offering_result_rows(exercises, students, best_scores),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="offering-{pk}-results.csv"'
            },
        )


def generate_enrollment_code(length: int = ENROLLMENT_CODE_LENGTH) -> str:
    return "".join(secrets.choice(ENROLLMENT_CODE_ALPHABET) for _ in range(length))


class EnrollmentCodeRotateInput(serializers.Serializer):
    open = serializers.BooleanField(required=False)


class EnrollmentCodeRotateData(serializers.Serializer):
    id = serializers.IntegerField()
    enrollment_code = serializers.CharField()
    visible_to_enroll = serializers.BooleanField()


class OfferingEnrollmentCodeRotate(AcademicView):
    """Gera um novo código de matrícula único para a turma."""

    @extend_schema(
        request=EnrollmentCodeRotateInput,
        responses=EnrollmentCodeRotateData,
    )
    def post(self, request, pk):
        access = self.access(request, pk)
        require_teacher(access)
        form = EnrollmentCodeRotateInput(data=request.data or {})
        form.is_valid(raise_exception=True)
        with transaction.atomic():
            offering = get_object_or_404(
                LegacyOffering.objects.select_for_update(), pk=pk
            )
            code = ""
            for _ in range(16):
                candidate = generate_enrollment_code()
                if not LegacyOffering.objects.filter(enrollment_code=candidate).exists():
                    code = candidate
                    break
            if not code:
                raise ValidationError(
                    "Não foi possível gerar um código de matrícula único."
                )
            offering.enrollment_code = code
            update_fields = ["enrollment_code"]
            if "open" in form.validated_data:
                offering.visible_to_enroll = form.validated_data["open"]
                update_fields.append("visible_to_enroll")
            offering.save(update_fields=tuple(update_fields))
        return Response(
            {
                "id": offering.pk,
                "enrollment_code": offering.enrollment_code,
                "visible_to_enroll": bool(offering.visible_to_enroll),
            }
        )


class BulkEnrollmentItemInput(serializers.Serializer):
    email = serializers.EmailField()
    action = serializers.ChoiceField(choices=("enroll", "ban", "unban", "remove"))
    role = serializers.IntegerField(min_value=0, max_value=2, default=0)


class BulkEnrollmentInput(serializers.Serializer):
    items = BulkEnrollmentItemInput(many=True, allow_empty=False, max_length=200)


class BulkEnrollmentAppliedData(serializers.Serializer):
    email = serializers.EmailField()
    action = serializers.CharField()
    role = serializers.IntegerField(allow_null=True)
    banned = serializers.BooleanField(allow_null=True)


class BulkEnrollmentErrorData(serializers.Serializer):
    email = serializers.EmailField()
    detail = serializers.CharField()


class BulkEnrollmentResultData(serializers.Serializer):
    applied = BulkEnrollmentAppliedData(many=True)
    errors = BulkEnrollmentErrorData(many=True)


class TeachingEnrollmentsBulk(AcademicView):
    """Matrícula, bloqueio, reativação ou remoção administrativa em lote na turma."""

    @extend_schema(request=BulkEnrollmentInput, responses=BulkEnrollmentResultData)
    def post(self, request, pk):
        access = self.access(request, pk)
        require_teacher(access)
        form = BulkEnrollmentInput(data=request.data)
        form.is_valid(raise_exception=True)
        items = form.validated_data["items"]

        applied: list[dict[str, object]] = []
        errors: list[dict[str, str]] = []
        with transaction.atomic():
            get_object_or_404(LegacyOffering.objects.select_for_update(), pk=pk)
            members = LegacyEnrollment.objects.filter(offering_id=pk)
            for item in items:
                email = item["email"].strip().lower()
                action = item["action"]
                role = item.get("role", 0)
                target_user = LegacyUser.objects.filter(email=email).first()
                current = (
                    members.filter(user=target_user).first()
                    if target_user is not None
                    else None
                )

                if not access.is_admin and (
                    (action == "enroll" and role == 2)
                    or (current is not None and current.role == 2)
                ):
                    errors.append(
                        {
                            "email": email,
                            "detail": "Somente administradores podem gerenciar professores.",
                        }
                    )
                    continue

                removing_teacher = (
                    current is not None
                    and current.role == 2
                    and not current.banned
                    and (
                        action in ("ban", "remove")
                        or (action == "enroll" and role != 2)
                    )
                )
                if (
                    removing_teacher
                    and not members.filter(role=2, banned=False)
                    .exclude(pk=current.pk)
                    .exists()
                ):
                    errors.append(
                        {
                            "email": email,
                            "detail": "A turma precisa manter um professor ativo.",
                        }
                    )
                    continue

                if action == "enroll":
                    if target_user is None or not target_user.confirmed:
                        errors.append(
                            {
                                "email": email,
                                "detail": "Conta confirmada não encontrada.",
                            }
                        )
                        continue
                    member, _ = members.update_or_create(
                        user=target_user,
                        defaults={"offering_id": pk, "role": role, "banned": False},
                    )
                    applied.append(
                        {
                            "email": email,
                            "action": action,
                            "role": member.role,
                            "banned": bool(member.banned),
                        }
                    )
                elif action in ("ban", "unban"):
                    if current is None:
                        errors.append(
                            {
                                "email": email,
                                "detail": "Participante não está matriculado na turma.",
                            }
                        )
                        continue
                    banned = action == "ban"
                    current.banned = banned
                    current.save(update_fields=("banned",))
                    applied.append(
                        {
                            "email": email,
                            "action": action,
                            "role": current.role,
                            "banned": banned,
                        }
                    )
                elif action == "remove":
                    if current is None:
                        errors.append(
                            {
                                "email": email,
                                "detail": "Participante não está matriculado na turma.",
                            }
                        )
                        continue
                    current.delete()
                    applied.append(
                        {
                            "email": email,
                            "action": action,
                            "role": None,
                            "banned": None,
                        }
                    )

        return Response({"applied": applied, "errors": errors})


def _read_case_bytes(case, key: str, max_remaining: int) -> bytes:
    is_input_file = key == "input" and case.input_type == 2 and bool(case.input)
    is_output_file = key == "output" and case.output_type == 4 and bool(case.output)
    rel = f"files/{case.input}" if is_input_file else CASE_FILES[key]
    target = contained(case_root(case.pk), rel)
    try:
        with target.open("rb") as fh:
            data = fh.read(max_remaining + 1)
    except FileNotFoundError:
        if is_input_file or is_output_file:
            return b""
        inline = getattr(case, key, None)
        data = inline.encode("utf-8") if isinstance(inline, str) else b""
    if len(data) > max_remaining:
        raise ValidationError("O pacote de casos excede o limite de 25 MB.")
    return data


def build_cases_zip(
    target_file,
    cases,
    *,
    extra_files_by_case: dict[int, list[str]],
    max_bytes: int = MAX_CASES_ZIP_BYTES,
) -> None:
    """Write all exercise test cases plus manifest.json into a ZIP archive."""
    remaining = max_bytes
    manifest: list[dict[str, object]] = []
    with zipfile.ZipFile(target_file, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for index, case in enumerate(cases, start=1):
            prefix = f"caso-{index:02d}"
            input_bytes = _read_case_bytes(case, "input", remaining)
            remaining -= len(input_bytes)
            output_bytes = _read_case_bytes(case, "output", remaining)
            remaining -= len(output_bytes)

            if case.input_type == 2 and case.input:
                archive.writestr(f"{prefix}.input/{case.input}", input_bytes)
            else:
                archive.writestr(f"{prefix}.in", input_bytes)

            if case.output_type == 4 and case.output:
                archive.writestr(f"{prefix}.expected/{case.output}", output_bytes)
            else:
                archive.writestr(f"{prefix}.out", output_bytes)

            for extra_name in extra_files_by_case.get(case.pk, []):
                if extra_name in RESERVED_CASE_FILENAMES or (
                    case.input_type == 2 and extra_name == case.input
                ):
                    continue
                extra_path = contained(case_root(case.pk), f"files/{extra_name}")
                if not extra_path.is_file():
                    continue
                with extra_path.open("rb") as fh:
                    extra_bytes = fh.read(remaining + 1)
                if len(extra_bytes) > remaining:
                    raise ValidationError("O pacote de casos excede o limite de 25 MB.")
                remaining -= len(extra_bytes)
                archive.writestr(f"{prefix}.files/{extra_name}", extra_bytes)

            manifest.append(
                {
                    "index": index,
                    "id": case.pk,
                    "weight": resolved_case_weight(case),
                    "cputime": case.cputime,
                    "input_type": case.input_type,
                    "output_type": case.output_type,
                    "input_filename": case.input if case.input_type == 2 else None,
                    "output_filename": case.output if case.output_type == 4 else None,
                    "show_input": bool(case.show_input),
                    "show_expected_output": bool(case.show_expected_output),
                    "show_user_output": bool(case.show_user_output),
                }
            )
        archive.writestr(
            "manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        )


class ExerciseCasesZip(AcademicView):
    """Exporta todos os casos de teste de um exercício em um arquivo ZIP."""

    @extend_schema(responses={(200, "application/zip"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        exercise = get_object_or_404(
            LegacyExercise, pk=pk, removed=False, ghost=False
        )
        require_teacher(self.access(request, exercise.offering_id))
        cases = list(
            LegacyExerciseCase.objects.select_related("case_weight")
            .filter(exercise=exercise)
            .order_by("id")
        )
        case_ids = [case.pk for case in cases]
        extra_files_by_case: dict[int, list[str]] = {cid: [] for cid in case_ids}
        if case_ids:
            for item in LegacyExerciseCaseFile.objects.filter(
                exercise_case_id__in=case_ids
            ).order_by("id"):
                extra_files_by_case.setdefault(item.exercise_case_id, []).append(
                    item.path
                )
        temp = SpooledTemporaryFile(max_size=2_000_000)  # noqa: SIM115
        try:
            build_cases_zip(temp, cases, extra_files_by_case=extra_files_by_case)
            temp.seek(0)
        except Exception:
            temp.close()
            raise
        return FileResponse(
            temp, as_attachment=True, filename=f"exercise-{pk}-cases.zip"
        )
