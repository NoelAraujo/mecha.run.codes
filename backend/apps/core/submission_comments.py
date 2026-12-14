from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .academic import AcademicView
from .models import LegacySubmission, SubmissionComment

MAX_COMMENT = 10_000


class CommentInput(serializers.Serializer):
    text = serializers.CharField(max_length=MAX_COMMENT, allow_blank=False)


class CommentData(serializers.ModelSerializer):
    class Meta:
        model = SubmissionComment
        fields = ("id", "author_email", "text", "created_at")


class SubmissionComments(AcademicView):
    def submission(self, request, pk):
        submission = get_object_or_404(
            LegacySubmission.objects.select_related("exercise"), pk=pk
        )
        return submission, self.access(request, submission.exercise.offering_id)

    @extend_schema(responses=CommentData(many=True))
    def get(self, request, pk):
        submission, access = self.submission(request, pk)
        if not access.can_read_submission(submission):
            from django.http import Http404

            raise Http404
        comments = SubmissionComment.objects.filter(submission=submission).order_by(
            "created_at", "id"
        )
        return Response(CommentData(comments, many=True).data)

    @extend_schema(request=CommentInput, responses={201: CommentData})
    def post(self, request, pk):
        submission, access = self.submission(request, pk)
        if not access.can_manage_offering():
            raise PermissionDenied
        form = CommentInput(data=request.data)
        form.is_valid(raise_exception=True)
        comment = SubmissionComment.objects.create(
            submission=submission,
            author_email=access.email,
            text=form.validated_data["text"],
        )
        return Response(CommentData(comment).data, status=201)
