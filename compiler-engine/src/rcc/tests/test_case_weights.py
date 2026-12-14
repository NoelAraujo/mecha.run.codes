"""Manual test case weights are loaded from PostgreSQL and used in compute_score."""

import unittest

from rcc.engine.grading import compute_score
from rcc.model import Commit, TestCase, TestCaseResult
from rcc.provider.data.postgres import apply_case_weights
from rcc.tests.test_prefetch import make_commit


def _case(case_id: int, weight: int = 1) -> TestCase:
    tc = TestCase(case_id, 1, 1, 1, True, True, 128, 5, 16, True, 1024, None, None)
    tc.weight = weight
    return tc


class ManualCaseWeightEngineTests(unittest.TestCase):
    def test_apply_case_weights_assigns_nonnegative_weights_and_keeps_default_one(
        self,
    ) -> None:
        cases = [_case(1), _case(2), _case(3)]
        apply_case_weights(cases, {1: 3, 2: 0})
        self.assertEqual([c.weight for c in cases], [3, 0, 1])

    def test_compute_score_weights_manual_cases_proportionally(self) -> None:
        commit = make_commit()
        cases = [_case(1, weight=3), _case(2, weight=1)]
        results = [
            TestCaseResult(commit.id, 1, "0.01", TestCaseResult.STATUS_CORRECT, ""),
            TestCaseResult(commit.id, 2, "0.01", TestCaseResult.STATUS_INCORRECT, ""),
        ]
        compute_score(commit, cases, results)
        self.assertAlmostEqual(commit.score, 7.5)
        self.assertEqual(commit.status, Commit.STATUS_INCOMPLETE)

        # Case with weight 0 failing does not stop full score / completion.
        commit2 = make_commit()
        cases2 = [_case(1, weight=4), _case(2, weight=0)]
        results2 = [
            TestCaseResult(commit2.id, 1, "0.01", TestCaseResult.STATUS_CORRECT, ""),
            TestCaseResult(commit2.id, 2, "0.01", TestCaseResult.STATUS_INCORRECT, ""),
        ]
        compute_score(commit2, cases2, results2)
        self.assertAlmostEqual(commit2.score, 10.0)
        self.assertEqual(commit2.status, Commit.STATUS_COMPLETED)


if __name__ == "__main__":
    unittest.main()
