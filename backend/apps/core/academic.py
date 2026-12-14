import base64
import json
from pathlib import Path

from django.conf import settings
from django.db.models import Q
from django.db.models.functions import Now
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .access import OfferingAccess
from .case_groups import case_group, resolved_case_weight
from .models import (
    GradingExecution,
    LegacyCaseResult,
    LegacyEnrollment,
    LegacyExercise,
    LegacyOffering,
    LegacySubmission,
    LegacyUser,
)
from .submission_files import original_zip_names, submission_filename
from .submission_limits import exercise_submission_limit

# Case content may be large; the comparison screen never needs the whole file.
CASE_TEXT_LIMIT = 64 * 1024
CASE_FILES = {"input": "in", "output": "out"}


def limited_text(value, limit=CASE_TEXT_LIMIT):
    if not isinstance(value, str):
        return None
    if len(value) <= limit:
        return value
    return f"{value[:limit]}\n[conteúdo truncado]"


def case_text(case, field):
    """Reads a case's content from its volume, falling back to the legacy column."""
    root = (Path(settings.RUNCODES_STORAGE_ROOT) / "cases" / str(case.pk)).resolve()
    relative = (
        f"files/{case.input}"
        if field == "input" and getattr(case, "input_type", None) == 2 and case.input
        else CASE_FILES[field]
    )
    target = (root / relative).resolve()
    if target.is_relative_to(root) and target != root:
        try:
            with target.open("rb") as stream:
                data = stream.read(CASE_TEXT_LIMIT + 1)
        except OSError:
            data = None
        if data is not None:
            if len(data) > CASE_TEXT_LIMIT:
                return None
            try:
                return data.decode("utf-8")
            except UnicodeDecodeError:
                return None
    if getattr(case, f"{field}_type", None) == 3:
        return None
    return limited_text(getattr(case, field, None))


class OfferingData(serializers.ModelSerializer):
    class Meta:
        model = LegacyOffering
        fields = ("id", "course_id", "year", "term", "classroom")


class ExerciseData(serializers.ModelSerializer):
    max_submissions = serializers.SerializerMethodField()

    class Meta:
        model = LegacyExercise
        fields = (
            "id",
            "offering_id",
            "title",
            "description",
            "open_date",
            "deadline",
            "max_submissions",
        )

    def get_max_submissions(self, exercise) -> int | None:
        return exercise_submission_limit(exercise)


class ExerciseDetailData(ExerciseData):
    can_view_results = serializers.BooleanField()
    can_edit = serializers.BooleanField()

    class Meta(ExerciseData.Meta):
        fields = (
            *ExerciseData.Meta.fields,
            "can_view_results",
            "can_edit",
            "type",
            "markdown",
        )


class SubmissionData(serializers.ModelSerializer):
    class Meta:
        model = LegacySubmission
        fields = ("id", "exercise_id", "status", "score", "corrects", "commit_time")


class GradingExecutionData(serializers.ModelSerializer):
    class Meta:
        model = GradingExecution
        fields = ("executor", "runtime", "created_at")


# Opening of the grader's message for code it refuses to run; the rest of the
# message names only the student's own file, line and construct.
REJECTION_PREFIX = "Uso não permitido"


def rejection_reason(submission) -> str | None:
    if submission.status != 6 or submission.compiled is not False:
        return None
    try:
        # The grader stores this column in Base64.
        text = base64.b64decode(submission.compiled_error or "", validate=True)
        message = text.decode()
    except ValueError:
        return None
    return message[:500] if message.startswith(REJECTION_PREFIX) else None


def submission_diagnostic(submission) -> str | None:
    if submission.status == 9:
        return "checker_error"
    if rejection_reason(submission):
        return "forbidden_code"
    if (
        submission.status in (4, 6)
        and submission.compiled is False
        and submission.compiled_error
    ):
        return "compilation_failed"
    if submission.status == 6:
        return "execution_failed"
    return None


class SubmissionDetailData(SubmissionData):
    diagnostic = serializers.SerializerMethodField()
    diagnostic_detail = serializers.SerializerMethodField()
    execution = serializers.SerializerMethodField()

    class Meta(SubmissionData.Meta):
        fields = (
            *SubmissionData.Meta.fields,
            "diagnostic",
            "diagnostic_detail",
            "execution",
        )

    @extend_schema_field(GradingExecutionData(allow_null=True))
    def get_execution(self, submission):
        record = (
            GradingExecution.objects.filter(submission_id=submission.pk)
            .order_by("-id")
            .first()
        )
        return GradingExecutionData(record).data if record else None

    def get_diagnostic(self, submission) -> str | None:
        return submission_diagnostic(submission)

    def get_diagnostic_detail(self, submission) -> str | None:
        return rejection_reason(submission)


class AcademicView(APIView):
    permission_classes = (IsAuthenticated,)

    def account(self, request):
        return get_object_or_404(
            LegacyUser.objects.only("email", "type", "confirmed"),
            email=request.user.get_username(),
            confirmed=True,
        )

    def access(self, request, offering_id):
        # Recheck enrollment on each request so changes apply to existing sessions.
        return OfferingAccess.for_account(self.account(request), offering_id)

    def submission(self, request, pk):
        submission = get_object_or_404(
            LegacySubmission.objects.select_related("exercise"), pk=pk
        )
        access = self.access(request, submission.exercise.offering_id)
        # Use the same response for missing and inaccessible submissions.
        if not access.can_read_submission(submission):
            raise Http404
        return submission


class OfferingView(AcademicView):
    @extend_schema(responses=OfferingData)
    def get(self, request, pk):
        offering = get_object_or_404(LegacyOffering, pk=pk)
        if not self.access(request, pk).can_read_offering():
            raise Http404
        return Response(OfferingData(offering).data)


class ExerciseView(AcademicView):
    @extend_schema(responses=ExerciseDetailData)
    def get(self, request, pk):
        exercises = LegacyExercise.objects.select_related("submission_limit").filter(
            removed=False
        )
        exercise = get_object_or_404(exercises, pk=pk)
        access = self.access(request, exercise.offering_id)
        if not access.can_read_offering():
            raise Http404
        if not access.can_manage_offering():
            exercise = get_object_or_404(
                # The legacy window opens strictly after its stored boundary.
                exercises.filter(Q(open_date__lt=Now()) | Q(show_before_opening=True)),
                pk=pk,
            )
        return Response(
            {
                **ExerciseData(exercise).data,
                "can_view_results": access.can_manage_offering(),
                "can_edit": not exercise.ghost
                and (access.is_admin or access.role == 2),
                "type": exercise.type,
                "markdown": exercise.markdown,
            }
        )


class SubmissionView(AcademicView):
    @extend_schema(responses=SubmissionDetailData)
    def get(self, request, pk):
        return Response(SubmissionDetailData(self.submission(request, pk)).data)


class SubmissionFileView(AcademicView):
    @extend_schema(
        responses={
            (200, "application/octet-stream"): OpenApiTypes.BINARY,
            (200, "application/zip"): OpenApiTypes.BINARY,
        }
    )
    def get(self, request, pk):
        submission = self.submission(request, pk)
        if not submission.aws_key:
            raise Http404
        root = (Path(settings.RUNCODES_STORAGE_ROOT) / "commits").resolve()
        target = (root / submission.aws_key).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise Http404
        is_zip = target.suffix.lower() == ".zip"
        names = original_zip_names([pk]) if is_zip else {}
        return FileResponse(
            target.open("rb"),
            as_attachment=True,
            filename=submission_filename(submission.aws_key, pk, names),
            content_type="application/zip" if is_zip else "application/octet-stream",
        )


class OfferingListView(AcademicView):
    @extend_schema(responses=OfferingData(many=True))
    def get(self, request):
        account = get_object_or_404(
            LegacyUser, email=request.user.get_username(), confirmed=True
        )
        offerings = LegacyOffering.objects.all()
        if account.type < 3:
            offerings = offerings.filter(
                pk__in=LegacyEnrollment.objects.filter(user_email=account)
                .exclude(banned=True)
                .values("offering_id")
            )
        return Response(
            OfferingData(offerings.order_by("-year", "-term", "id"), many=True).data
        )


class ExerciseListView(AcademicView):
    @extend_schema(responses=ExerciseData(many=True))
    def get(self, request, pk):
        access = self.access(request, pk)
        if not access.can_read_offering():
            raise Http404
        exercises = LegacyExercise.objects.select_related("submission_limit").filter(
            offering_id=pk, removed=False
        )
        if not access.can_manage_offering():
            exercises = exercises.filter(
                Q(open_date__lt=Now()) | Q(show_before_opening=True)
            )
        return Response(
            ExerciseData(exercises.order_by("deadline", "id"), many=True).data
        )


class SubmissionHistoryView(AcademicView):
    @extend_schema(responses=SubmissionData(many=True))
    def get(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False)
        access = self.access(request, exercise.offering_id)
        if not access.can_read_offering():
            raise Http404
        records = LegacySubmission.objects.filter(
            exercise_id=pk, user_email_id=access.email
        )
        return Response(
            SubmissionData(
                records.order_by("-commit_time", "-id")[:100], many=True
            ).data
        )


class CaseData(serializers.ModelSerializer):
    diagnostic = serializers.SerializerMethodField()
    ctest_summary = serializers.SerializerMethodField()
    test_group = serializers.SerializerMethodField()
    weight = serializers.SerializerMethodField()
    input = serializers.SerializerMethodField()
    show_input = serializers.SerializerMethodField()
    expected_output = serializers.SerializerMethodField()
    show_expected_output = serializers.SerializerMethodField()
    user_output = serializers.SerializerMethodField()
    show_user_output = serializers.SerializerMethodField()
    user_output_state = serializers.SerializerMethodField()

    class Meta:
        model = LegacyCaseResult
        fields = (
            "exercise_case_id",
            "status",
            "cputime",
            "memused",
            "diagnostic",
            "ctest_summary",
            "test_group",
            "weight",
            "input",
            "show_input",
            "expected_output",
            "show_expected_output",
            "user_output",
            "show_user_output",
            "user_output_state",
        )

    def case(self, result):
        return self.context.get("cases", {}).get(result.exercise_case_id)

    def staff(self) -> bool:
        # Teachers, monitors and administrators compare every case, open or closed.
        return bool(self.context.get("staff"))

    def released(self, result, flag) -> bool:
        if self.staff():
            return True
        case = self.case(result)
        return case is not None and bool(getattr(case, flag, False))

    def get_show_input(self, result) -> bool:
        return self.released(result, "show_input")

    def get_input(self, result) -> str | None:
        case = self.case(result)
        if not self.get_show_input(result) or case is None:
            return None
        return case_text(case, "input")

    def get_show_expected_output(self, result) -> bool:
        return self.released(result, "show_expected_output")

    def get_expected_output(self, result) -> str | None:
        case = self.case(result)
        if not self.get_show_expected_output(result) or case is None:
            return None
        return case_text(case, "output")

    def get_show_user_output(self, result) -> bool:
        return self.released(result, "show_user_output")

    def get_user_output(self, result) -> str | None:
        if not self.get_show_user_output(result) or result.output_type == 3:
            return None
        return limited_text(result.output)

    @extend_schema_field(
        {
            "type": "string",
            "enum": ["available", "binary", "not_stored", "unavailable", "withheld"],
        }
    )
    def get_user_output_state(self, result) -> str:
        if not self.get_show_user_output(result):
            return "withheld"
        if result.output_type == 3:
            return "binary"
        if result.status == 1:
            # O motor não guarda uma cópia da saída de um caso correto; ela é
            # igual à esperada. Não confundir isso com uma saída vazia.
            return "not_stored"
        if not isinstance(result.output, str):
            return "unavailable"
        return "available"

    def get_diagnostic(self, case) -> str:
        # The engine's raw output may contain private data or workspace paths.
        result = {1: "correct", 2: "malformed"}.get(case.status)
        if result:
            return result
        return {
            "SIGXCPU": "time_limit",
            "SIGXFSZ": "output_limit",
            "SIGSEGV": "runtime_error",
            "SIGABRT": "runtime_error",
            "SIGFPE": "runtime_error",
            "-1": "checker_error",
        }.get(case.status_message, "incorrect")

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_test_group(self, result) -> str | None:
        """Group names are shown to everyone so the grade can be understood."""
        group = case_group(result.exercise_case_id)
        return group["group"] if group else None

    def get_weight(self, result) -> int:
        case = self.case(result)
        if case is not None:
            return resolved_case_weight(case)
        group = case_group(result.exercise_case_id)
        return group["weight"] if group else 1

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_ctest_summary(self, result) -> dict[str, object] | None:
        """Expose only bounded CTest diagnostics to staff, never its raw text."""
        if not self.staff() or not isinstance(result.status_message, str):
            return None
        try:
            summary = json.loads(result.status_message)
        except TypeError, ValueError:
            return None
        if not isinstance(summary, dict) or summary.get("kind") != "ctest":
            return None
        report = summary.get("report")
        if isinstance(report, str) and report in {
            "missing",
            "invalid",
            "incomplete",
            "build_failed",
            "invalid_or_missing",
        }:
            return {"kind": "ctest", "report": report}
        counts = tuple(summary.get(name) for name in ("passed", "failed", "skipped"))
        names = summary.get("failure_names")
        if any(type(value) is not int or not 0 <= value <= 100_000 for value in counts):
            return {"kind": "ctest", "report": "invalid"}
        if not isinstance(names, list) or any(
            not isinstance(name, str) for name in names
        ):
            return {"kind": "ctest", "report": "invalid"}
        result = summary.get("result")
        accepted_results = {
            "passed",
            "runtime_signal",
            "no_tests_executed",
            "execution_failed",
            "assertion_failure",
            "failed",
        }
        data: dict[str, object] = {
            "kind": "ctest",
            "passed": counts[0],
            "failed": counts[1],
            "skipped": counts[2],
            "failure_names": [name[:200] for name in names[:20]],
        }
        if isinstance(result, str) and result in accepted_results:
            data["result"] = result
        return data


class SubmissionCasesView(AcademicView):
    def submission(self, request, pk):
        submission = get_object_or_404(
            LegacySubmission.objects.select_related("exercise"), pk=pk
        )
        return submission, self.access(request, submission.exercise.offering_id)

    @extend_schema(responses=CaseData(many=True))
    def get(self, request, pk):
        submission, access = self.submission(request, pk)
        if not access.can_read_submission(submission):
            raise Http404
        cases = list(
            LegacyCaseResult.objects.filter(commit=submission)
            .select_related("exercise_case__case_weight")
            .order_by("exercise_case_id")
        )
        context = {
            "staff": access.can_manage_offering(),
            "cases": {case.exercise_case_id: case.exercise_case for case in cases},
        }
        return Response(CaseData(cases, many=True, context=context).data)
