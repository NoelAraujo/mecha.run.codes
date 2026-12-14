from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.core.models import SubmissionComment
from apps.core.submission_comments import CommentData, CommentInput


class SubmissionCommentTests(SimpleTestCase):
    def test_text_is_required_and_bounded(self):
        assert not CommentInput(data={"text": ""}).is_valid()
        assert not CommentInput(data={"text": "x" * 10_001}).is_valid()
        assert CommentInput(data={"text": "Revise a leitura da entrada."}).is_valid()

    def test_serializer_exposes_only_safe_fields(self):
        comment = SimpleNamespace(
            id=7,
            author_email="professor@example.invalid",
            text="Bom trabalho.",
            created_at="2026-11-25T12:00:00Z",
        )
        data = CommentData(comment).data
        self.assertEqual(data["author_email"], "professor@example.invalid")
        self.assertNotIn("submission", data)

    def test_table_is_separate_from_legacy_schema(self):
        self.assertEqual(SubmissionComment._meta.db_table, "submission_comments")
