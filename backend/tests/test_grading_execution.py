from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.core.academic import SubmissionDetailData
from apps.core.models import GradingExecution


class GradingExecutionTests(SimpleTestCase):
    def test_detail_exposes_the_latest_execution(self):
        record = SimpleNamespace(
            executor="unkernel",
            runtime="node v24.16.0 / unkernel 0.2.0",
            created_at="2026-11-25T12:00:00Z",
        )

        class Query:
            def filter(self, **_kwargs):
                return self

            def order_by(self, _field):
                return self

            def first(self):
                return record

        original = GradingExecution.objects
        GradingExecution.objects = SimpleNamespace(filter=lambda **_kwargs: Query())
        try:
            data = SubmissionDetailData().get_execution(SimpleNamespace(pk=1))
        finally:
            GradingExecution.objects = original
        self.assertEqual(data["executor"], "unkernel")
        self.assertIn("v24.16.0", data["runtime"])

    def test_detail_has_no_execution_for_older_submissions(self):
        class Query:
            def filter(self, **_kwargs):
                return self

            def order_by(self, _field):
                return self

            def first(self):
                return None

        original = GradingExecution.objects
        GradingExecution.objects = SimpleNamespace(filter=lambda **_kwargs: Query())
        try:
            self.assertIsNone(
                SubmissionDetailData().get_execution(SimpleNamespace(pk=1))
            )
        finally:
            GradingExecution.objects = original

    def test_table_name_is_separate_from_the_legacy_schema(self):
        self.assertEqual(GradingExecution._meta.db_table, "grading_executions")
