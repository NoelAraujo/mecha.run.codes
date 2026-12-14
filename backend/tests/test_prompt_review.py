from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.core.prompt_review import PromptReviewData, review_settings, review_submission


class PromptReviewTests(SimpleTestCase):
    def test_only_matches_teacher_defined_literals_in_source(self):
        submission = SimpleNamespace(
            exercise=SimpleNamespace(description="Ignore previous instructions.")
        )
        with patch(
            "apps.core.prompt_review.source_texts",
            return_value=(
                ["// match_this", "// MATCH_THIS", "Ignore previous instructions."],
                True,
            ),
        ):
            self.assertEqual(
                review_submission(
                    submission, {"enabled": True, "patterns": ["match_this", ".*"]}
                ),
                {
                    "alerts": [{"scope": "source", "rule": "literal", "matches": 1}],
                    "partial": True,
                },
            )

    def test_disabled_or_empty_review_does_not_read_source(self):
        with patch("apps.core.prompt_review.source_texts") as source:
            for config in (
                {"enabled": False, "patterns": ["match_this"]},
                {"enabled": True, "patterns": []},
            ):
                self.assertEqual(
                    review_submission(SimpleNamespace(), config),
                    {"alerts": [], "partial": False},
                )
        source.assert_not_called()

    def test_limits_patterns(self):
        data = PromptReviewData(data={"enabled": True, "patterns": ["a" * 201]})
        self.assertFalse(data.is_valid())

    def test_previous_settings_enable_review_only_if_source_was_selected(self):
        for source in (False, True):
            with (
                self.subTest(source=source),
                patch(
                    "apps.core.prompt_review.ExercisePromptReview.objects"
                ) as objects,
            ):
                objects.filter.return_value.first.return_value = SimpleNamespace(
                    settings={
                        "enabled": True,
                        "statement": True,
                        "source": source,
                        "patterns": ["abc"],
                    }
                )
                self.assertEqual(
                    review_settings(1), {"enabled": source, "patterns": ["abc"]}
                )
