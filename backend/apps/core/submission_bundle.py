"""Resumo em lote de entregas, casos e comentários.

O login precisa do histórico de cada exercício. Buscar detalhe, casos e
comentários de cada entrega custava três requisições por linha. Esta rota
devolve tudo em uma consulta por exercício, respeitando a mesma visibilidade de
`SubmissionCasesView` e `SubmissionComments`.
"""

from collections import defaultdict

from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.response import Response

from .academic import (
    AcademicView,
    CaseData,
    SubmissionData,
    rejection_reason,
    submission_diagnostic,
)
from .models import (
    LegacyCaseResult,
    LegacyExercise,
    LegacySubmission,
    SubmissionComment,
)


class BundleCommentData(serializers.ModelSerializer):
    class Meta:
        model = SubmissionComment
        fields = ("id", "author_email", "text", "created_at")


class BundleSubmissionData(SubmissionData):
    user_email_id = serializers.CharField()
    diagnostic = serializers.SerializerMethodField()
    diagnostic_detail = serializers.SerializerMethodField()
    cases = serializers.SerializerMethodField()
    comments = serializers.SerializerMethodField()

    class Meta(SubmissionData.Meta):
        fields = (
            *SubmissionData.Meta.fields,
            "user_email_id",
            "diagnostic",
            "diagnostic_detail",
            "cases",
            "comments",
        )

    def get_diagnostic(self, submission) -> str | None:
        return submission_diagnostic(submission)

    def get_diagnostic_detail(self, submission) -> str | None:
        return rejection_reason(submission)

    @extend_schema_field(CaseData(many=True))
    def get_cases(self, submission):
        return CaseData(
            self.context["cases_by_commit"].get(submission.pk, []),
            many=True,
            context=self.context["case_context"],
        ).data

    @extend_schema_field(BundleCommentData(many=True))
    def get_comments(self, submission):
        return BundleCommentData(
            self.context["comments_by_commit"].get(submission.pk, []), many=True
        ).data


IN_PROGRESS_STATUSES = {0, 1, 2, 3, 10, 11}


def _bundle_context(ids, staff):
    case_results = list(
        LegacyCaseResult.objects.filter(commit_id__in=ids)
        .select_related("exercise_case__case_weight")
        .order_by("exercise_case_id")
    )
    cases_by_commit = defaultdict(list)
    cases = {}
    for result in case_results:
        cases_by_commit[result.commit_id].append(result)
        cases[result.exercise_case_id] = result.exercise_case

    comments = SubmissionComment.objects.filter(submission_id__in=ids).order_by(
        "created_at", "id"
    )
    comments_by_commit = defaultdict(list)
    for comment in comments:
        comments_by_commit[comment.submission_id].append(comment)
    return {
        "cases_by_commit": cases_by_commit,
        "comments_by_commit": comments_by_commit,
        "case_context": {"staff": staff, "cases": cases},
    }


class SubmissionItemBundleView(AcademicView):
    """Detalhe de uma submissão com casos e comentários em uma chamada."""

    @extend_schema(responses=BundleSubmissionData)
    def get(self, request, pk):
        submission = self.submission(request, pk)
        staff = self.access(
            request, submission.exercise.offering_id
        ).can_manage_offering()
        if submission.status in IN_PROGRESS_STATUSES:
            context = {
                "cases_by_commit": {},
                "comments_by_commit": {},
                "case_context": {"staff": staff, "cases": {}},
            }
        else:
            context = _bundle_context([submission.pk], staff)
        return Response(BundleSubmissionData(submission, context=context).data)


class SubmissionBundleView(AcademicView):
    @extend_schema(responses=BundleSubmissionData(many=True))
    def get(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False)
        access = self.access(request, exercise.offering_id)
        if not access.can_read_offering():
            raise Http404

        limit = self.positive_param(request, "limit", 100, 100)
        offset = self.positive_param(request, "offset", 0, 100_000)
        records = LegacySubmission.objects.filter(exercise_id=pk)
        if not access.can_manage_offering():
            records = records.filter(user_email_id=access.email)
        records = list(records.order_by("-commit_time", "-id")[offset : offset + limit])
        ids = [record.pk for record in records]
        context = _bundle_context(ids, access.can_manage_offering())
        return Response(BundleSubmissionData(records, many=True, context=context).data)

    @staticmethod
    def positive_param(request, name, default, maximum):
        try:
            value = int(request.query_params.get(name, default))
        except TypeError, ValueError:
            value = default
        return max(0, min(value, maximum))
