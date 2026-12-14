import asyncio
import io
import itertools
import json
import tempfile
import unittest
import zipfile
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

from rcc.engine.grading import compute_score
from rcc.engine.workspace import (
    compilation_timeout,
    copy_test_case_files,
    create_container_cfg_file,
    ctest_group_filter,
    policy_violation,
    read_ctest_group,
)
from rcc.model.commit import Commit
from rcc.model.test_case import TestCase, TestCaseResult


def case(case_id: int, weight: int | None = None, files=()) -> TestCase:
    result = TestCase(
        case_id, 1, 1, 1, False, False, 128, 3, 16, False, 1024, None, None, list(files)
    )
    if weight is not None:
        result.weight = weight
    return result


def graded(cases, statuses):
    commit = SimpleNamespace(status=Commit.STATUS_PROCESSING, score=0.0, corrects=0)
    results = [
        TestCaseResult(1, item.id, 0, status, "")
        for item, status in zip(cases, statuses)
    ]
    compute_score(commit, cases, results)
    return commit


class WeightedScoreTests(unittest.TestCase):
    OK = TestCaseResult.STATUS_CORRECT
    BAD = TestCaseResult.STATUS_INCORRECT

    def test_score_is_proportional_to_the_weight_of_correct_cases(self):
        commit = graded([case(1, 3), case(2, 1)], [self.OK, self.BAD])
        self.assertEqual(commit.score, 7.5)
        self.assertEqual(commit.corrects, 1)
        self.assertEqual(commit.status, Commit.STATUS_INCOMPLETE)

    def test_cases_without_weight_keep_the_unweighted_score(self):
        commit = graded([case(1), case(2), case(3)], [self.OK, self.OK, self.BAD])
        self.assertEqual(commit.score, 10.0 * (2 / 3))

    def test_all_correct_is_ten(self):
        commit = graded([case(1, 7), case(2, 13)], [self.OK, self.OK])
        self.assertEqual(commit.score, 10.0)
        self.assertEqual(commit.status, Commit.STATUS_COMPLETED)


class ZeroWeightTests(unittest.TestCase):
    OK = TestCaseResult.STATUS_CORRECT
    BAD = TestCaseResult.STATUS_INCORRECT

    def test_zero_weight_cases_neither_add_nor_remove_points(self):
        for status in (self.OK, self.BAD):
            commit = graded([case(1, 0), case(2, 4)], [status, self.OK])
            self.assertEqual(commit.score, 10.0)
            self.assertEqual(commit.status, Commit.STATUS_COMPLETED)
        commit = graded([case(1, 0), case(2, 4)], [self.OK, self.BAD])
        self.assertEqual(commit.score, 0.0)

    def test_an_exercise_with_no_weight_at_all_scores_zero(self):
        self.assertEqual(graded([case(1, 0)], [self.OK]).score, 0.0)

    def test_group_file_accepts_zero(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "ctest-group.json"
            path.write_text('{"group":"InstanceView","weight":0}')
            self.assertEqual(read_ctest_group(str(path)), ("InstanceView", 0))


class RejectionTests(unittest.TestCase):
    def test_forbidden_code_is_reported_only_for_unit_test_exercises(self):
        with tempfile.TemporaryDirectory() as temp:
            Path(temp, "src").mkdir()
            Path(temp, "src/a.cpp").write_text("void f(){ exit(0); }")
            Path(temp, "test_1/ctest-suite").mkdir(parents=True)
            cfg = SimpleNamespace(src_dir="src")
            commit = SimpleNamespace(student_files=["a.cpp"])
            suite = case(1, files=["ctest-suite.zip"])
            self.assertIn("exit", policy_violation(cfg, commit, [suite], temp))
            self.assertIsNone(policy_violation(cfg, commit, [case(2)], temp))


class ModelCorrespondenceTests(unittest.TestCase):
    """compute_score against the reference of formal/WeightedScore.lean."""

    def test_matches_exact_ratio_for_every_pattern_with_unequal_weights(self):
        ok, bad = TestCaseResult.STATUS_CORRECT, TestCaseResult.STATUS_INCORRECT
        for weights in itertools.product((0, 1, 7, 100), repeat=3):
            for passed in itertools.product((False, True), repeat=3):
                cases = [case(i, w) for i, w in enumerate(weights, 1)]
                commit = graded(cases, [ok if p else bad for p in passed])
                if not sum(weights):
                    self.assertEqual(commit.score, 0.0)
                    continue
                expected = Fraction(
                    10 * sum(w for w, p in zip(weights, passed) if p), sum(weights)
                )
                self.assertAlmostEqual(commit.score, float(expected), places=12)
                if all(passed):
                    self.assertEqual(commit.score, 10.0)


class GroupFileTests(unittest.TestCase):
    def test_filter_matches_plain_parameterized_and_typed_names_only_of_the_group(self):
        import re

        pattern = re.compile(ctest_group_filter("SSPTest"))
        for name in ("SSPTest.A", "Small/SSPTest.A/0", "SSPTest/0.A", "I/SSPTest/1.A"):
            self.assertTrue(pattern.search(name), name)
        for name in ("SSPTestExtra.A", "MySSPTest.A", "Other.SSPTest"):
            self.assertFalse(pattern.search(name), name)

    def test_rejects_invalid_group_files(self):
        for content in (
            b"{",
            b"[]",
            b'{"group":"a b","weight":1}',
            b'{"group":"A\'$(x)","weight":1}',
            b'{"group":"A","weight":-1}',
            b'{"group":"A","weight":true}',
        ):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "ctest-group.json"
                path.write_bytes(content)
                with self.assertRaises(ValueError):
                    read_ctest_group(str(path))

    def test_preparing_a_case_reads_group_and_weight_into_the_container_config(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as result:
            result.writestr("CMakeLists.txt", "")

        class Storage:
            def fetch_test_case_input_file(self, _case, destination):
                Path(destination).write_bytes(b"")

            def fetch_test_case_files(self, _case, directory):
                Path(directory, "ctest-suite.zip").write_bytes(archive.getvalue())
                Path(directory, "ctest-group.json").write_text(
                    json.dumps({"group": "TspEXACT", "weight": 4})
                )

        prepared = case(9, files=["ctest-suite.zip", "ctest-group.json"])
        with tempfile.TemporaryDirectory() as temp:
            asyncio.run(
                copy_test_case_files(Storage(), [prepared], temp, asyncio.Semaphore(1))
            )
            self.assertEqual(prepared.weight, 4)
            cfg = SimpleNamespace(
                monitor_max_file_size=1,
                monitor_max_mem_size=2,
                compilation_timeout=10,
                container_cfg_file="container.config",
            )
            commit = SimpleNamespace(
                language=None, src_files=["a.cpp"], fname="a.cpp", include_dirs=[]
            )
            create_container_cfg_file(cfg, commit, [prepared], temp)
            written = Path(temp, "container.config").read_text()
        self.assertIn(f"f_9='{ctest_group_filter('TspEXACT')}'", written)
        self.assertIn("compilation_timeout=120", written)

    def test_only_suites_raise_the_compilation_timeout(self):
        cfg = SimpleNamespace(compilation_timeout=10)
        self.assertEqual(compilation_timeout(cfg, [case(1)]), 10)
        self.assertEqual(
            compilation_timeout(cfg, [case(1, files=["ctest-suite.zip"])]), 120
        )
        cfg.compilation_timeout = 300
        self.assertEqual(
            compilation_timeout(cfg, [case(1, files=["ctest-suite.zip"])]), 300
        )


if __name__ == "__main__":
    unittest.main()
