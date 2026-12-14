"""Estatísticas históricas por turma/exercício/período.

Os casos usam dados sintéticos e o PostgreSQL de homologação, porque as tabelas
legadas (`commits`, `enrollments`, `exercises`) são `managed=False`. Comando:

    PGPASSWORD=asdasd33 RUNCODES_DB_HOST=127.0.0.1 RUNCODES_DB_PORT=55432 \\
    RUNCODES_DB_PASSWORD=asdasd33 .venv/bin/pytest \\
    tests/test_teaching_statistics.py -q --reuse-db
"""

import os
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.core.models import (
    LegacyCourse,
    LegacyEnrollment,
    LegacyExercise,
    LegacyOffering,
    LegacySubmission,
    LegacyUniversity,
    LegacyUser,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("RUNCODES_DB_HOST"),
    reason="Requer PostgreSQL legado; aponte RUNCODES_DB_* e use --reuse-db.",
)

SCOPED = "/api/v1/offerings/{}/teaching/statistics/history"
GLOBAL = "/api/v1/administration/statistics/history"


def aware(day, hour=12, minute=0):
    return timezone.make_aware(
        datetime(day.year, day.month, day.day, hour, minute),
        timezone.get_current_timezone(),
    )


class StatisticsTestCase(TestCase):
    """Duas turmas de períodos distintos, com professor, monitor e alunos."""

    def setUp(self):
        self.university = LegacyUniversity.objects.create(
            abbreviation="IME", name="Instituto de Matemática", state="SP"
        )
        self.course = LegacyCourse.objects.create(
            code="MAC0110",
            title="Introdução à Computação",
            university_id=self.university.id,
        )
        self.old_offering = LegacyOffering.objects.create(
            course=self.course,
            year=2025,
            term=2,
            classroom="T2",
            end_date=date(2025, 12, 20),
        )
        self.offering = LegacyOffering.objects.create(
            course=self.course,
            year=2026,
            term=1,
            classroom="T1",
            end_date=date(2026, 6, 30),
        )
        self.admin = self.account("admin@example.invalid", "Admin", 3)
        self.teacher = self.account("teacher@example.invalid", "Professor", 2)
        self.other_teacher = self.account("other@example.invalid", "Outro", 2)
        self.monitor = self.account("monitor@example.invalid", "Monitor", 0)
        self.student = self.account("student@example.invalid", "Aluna", 0)
        self.second = self.account("second@example.invalid", "Aluno", 0)
        self.third = self.account("third@example.invalid", "Aluno", 0)

        LegacyEnrollment.objects.create(
            offering=self.offering, user_email=self.teacher, role=2
        )
        LegacyEnrollment.objects.create(
            offering=self.offering, user_email=self.monitor, role=1
        )
        LegacyEnrollment.objects.create(
            offering=self.offering, user_email=self.student, role=0
        )
        LegacyEnrollment.objects.create(
            offering=self.offering, user_email=self.second, role=0
        )
        # `third` está matriculado mas não enviou nada: entra no denominador.
        LegacyEnrollment.objects.create(
            offering=self.offering, user_email=self.third, role=0
        )
        LegacyEnrollment.objects.create(
            offering=self.old_offering, user_email=self.other_teacher, role=2
        )

        self.exercise = self.make_exercise("Soma", self.offering, date(2026, 2, 10))
        self.other_exercise = self.make_exercise(
            "Média", self.offering, date(2026, 2, 20)
        )
        self.old_exercise = self.make_exercise(
            "Soma antiga", self.old_offering, date(2025, 12, 1)
        )

    @staticmethod
    def account(email, name, role, confirmed=True):
        legacy = LegacyUser.objects.create(
            email=email,
            name=name,
            password="legacy-hash",
            type=role,
            creation=timezone.now(),
            confirmed=confirmed,
        )
        get_user_model().objects.create_user(
            username=email, email=email, password="senha-forte-123"
        )
        return legacy

    @staticmethod
    def make_exercise(title, offering, deadline):
        return LegacyExercise.objects.create(
            offering=offering,
            title=title,
            user_email="teacher@example.invalid",
            type=0,
            deadline=aware(deadline, 23, 59),
        )

    def login(self, account):
        self.client.force_login(get_user_model().objects.get(username=account.email))

    def submission(
        self,
        exercise,
        account=None,
        when=date(2026, 2, 1),
        status=5,
        score=Decimal("8.00"),
        queue_seconds=None,
        grading_seconds=None,
    ):
        commit_time = aware(when)
        started = finished = None
        if queue_seconds is not None:
            started = commit_time + timedelta(seconds=queue_seconds)
        if grading_seconds is not None:
            started = started or commit_time
            finished = started + timedelta(seconds=grading_seconds)
        return LegacySubmission.objects.create(
            user_email=account or self.student,
            exercise=exercise,
            commit_time=commit_time,
            status=status,
            score=score,
            compilation_started=started,
            compilation_finished=finished,
        )

    def history(self, path=None, **params):
        defaults = {"start": "2026-02-01", "end": "2026-02-10"}
        defaults.update(params)
        response = self.client.get(path or SCOPED.format(self.offering.id), defaults)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def assert_status(self, response, expected):
        self.assertEqual(response.status_code, expected, response.content)


class HistoryPermissionTests(StatisticsTestCase):
    def test_anonymous_cannot_read_history(self):
        self.assert_status(self.client.get(GLOBAL), 403)
        self.assert_status(self.client.get(SCOPED.format(self.offering.id)), 403)

    def test_student_and_monitor_cannot_read_history(self):
        for account in (self.student, self.monitor):
            self.login(account)
            with self.subTest(account=account.email):
                self.assert_status(self.client.get(GLOBAL), 403)
                self.assert_status(
                    self.client.get(SCOPED.format(self.offering.id)), 403
                )

    def test_professor_reads_only_own_offering(self):
        self.login(self.teacher)
        self.assert_status(self.client.get(SCOPED.format(self.offering.id)), 200)
        self.assert_status(self.client.get(SCOPED.format(self.old_offering.id)), 404)
        self.assert_status(self.client.get(GLOBAL), 403)

    def test_unconfirmed_professor_is_refused(self):
        self.teacher.confirmed = False
        self.teacher.save(update_fields=("confirmed",))
        self.login(self.teacher)
        self.assert_status(self.client.get(SCOPED.format(self.offering.id)), 403)

    def test_admin_reads_any_offering_and_the_global_view(self):
        self.login(self.admin)
        self.assert_status(self.client.get(SCOPED.format(self.offering.id)), 200)
        self.assert_status(self.client.get(SCOPED.format(self.old_offering.id)), 200)
        self.assert_status(self.client.get(GLOBAL), 200)


class HistorySeriesTests(StatisticsTestCase):
    def test_daily_series_fills_gaps_and_counts_statuses(self):
        self.submission(
            self.exercise, self.student, date(2026, 2, 1), 5, Decimal("9.00")
        )
        self.submission(self.exercise, self.second, date(2026, 2, 1), 0, None)
        self.submission(
            self.exercise, self.second, date(2026, 2, 3), 4, Decimal("3.00")
        )
        self.submission(
            self.other_exercise, self.student, date(2026, 2, 3), 6, Decimal("6.00")
        )
        self.login(self.teacher)
        data = self.history()

        self.assertEqual(data["scope"]["offering"]["id"], self.offering.id)
        self.assertEqual(data["scope"]["start"], "2026-02-01")
        self.assertEqual(data["scope"]["end"], "2026-02-10")
        self.assertEqual(
            [item["date"] for item in data["by_day"]],
            [f"2026-02-{day:02d}" for day in range(1, 11)],
        )
        by_date = {item["date"]: item for item in data["by_day"]}
        self.assertEqual(by_date["2026-02-01"]["total"], 2)
        self.assertEqual(by_date["2026-02-01"]["students"], 2)
        self.assertEqual(by_date["2026-02-01"]["by_status"], {"5": 1, "0": 1})
        self.assertEqual(by_date["2026-02-02"]["total"], 0)
        self.assertEqual(by_date["2026-02-03"]["total"], 2)
        self.assertEqual(by_date["2026-02-03"]["by_status"], {"4": 1, "6": 1})
        self.assertEqual(data["totals"]["submissions"], 4)
        self.assertEqual(data["totals"]["students"], 2)
        self.assertEqual(
            {item["status"]: item["count"] for item in data["by_status"]},
            {0: 1, 4: 1, 5: 1, 6: 1},
        )
        self.assertTrue(all(item["label"] for item in data["by_status"]))

    def test_grade_statistics_include_mean_median_and_distribution(self):
        for score in ("4.00", "6.00", "8.00", "10.00"):
            self.submission(
                self.exercise, self.student, date(2026, 2, 2), 5, Decimal(score)
            )
        self.submission(self.exercise, self.second, date(2026, 2, 2), 0, None)
        self.login(self.teacher)
        data = self.history()

        self.assertEqual(data["totals"]["graded"], 4)
        self.assertEqual(data["totals"]["pending"], 1)
        self.assertEqual(data["totals"]["mean"], 7.0)
        self.assertEqual(data["totals"]["median"], 7.0)
        self.assertEqual(data["totals"]["min"], 4.0)
        self.assertEqual(data["totals"]["max"], 10.0)
        self.assertEqual(data["grades"]["samples"], 4)
        distribution = {
            item["label"]: item["count"] for item in data["grades"]["distribution"]
        }
        self.assertEqual(
            distribution,
            {
                "0–1": 0,
                "1–2": 0,
                "2–3": 0,
                "3–4": 0,
                "4–5": 1,
                "5–6": 0,
                "6–7": 1,
                "7–8": 0,
                "8–9": 1,
                "9–10": 1,
            },
        )
        self.assertEqual(data["grades"]["distribution"][0]["from"], 0)
        self.assertEqual(data["grades"]["distribution"][-1]["to"], 10)

    def test_completion_uses_enrolled_students_and_best_grade(self):
        # Duas entregas da mesma aluna; apenas a melhor nota conta.
        self.submission(
            self.exercise, self.student, date(2026, 2, 2), 4, Decimal("4.00")
        )
        self.submission(
            self.exercise, self.student, date(2026, 2, 3), 5, Decimal("8.00")
        )
        self.submission(
            self.other_exercise, self.second, date(2026, 2, 4), 5, Decimal("5.00")
        )
        self.login(self.teacher)
        data = self.history()

        self.assertEqual(data["totals"]["enrolled_students"], 3)
        self.assertEqual(data["totals"]["completed_students"], 2)
        self.assertAlmostEqual(data["totals"]["completion_rate"], 2 / 3, places=4)
        rows = {item["id"]: item for item in data["by_exercise"]}
        self.assertEqual(rows[self.exercise.id]["completed_students"], 1)
        self.assertEqual(rows[self.exercise.id]["students"], 1)
        self.assertEqual(rows[self.exercise.id]["submissions"], 2)
        self.assertEqual(rows[self.exercise.id]["mean"], 6.0)
        self.assertAlmostEqual(
            rows[self.exercise.id]["completion_rate"], 1 / 3, places=4
        )
        self.assertEqual(rows[self.other_exercise.id]["completed_students"], 1)
        self.assertAlmostEqual(
            rows[self.other_exercise.id]["completion_rate"], 1 / 3, places=4
        )

    def test_queue_and_grading_times_when_available(self):
        self.submission(
            self.exercise,
            self.student,
            date(2026, 2, 2),
            5,
            Decimal("9.00"),
            queue_seconds=10,
            grading_seconds=4,
        )
        self.submission(
            self.exercise,
            self.second,
            date(2026, 2, 2),
            4,
            Decimal("2.00"),
            queue_seconds=30,
            grading_seconds=6,
        )
        # Sem carimbos: não entra na amostra de tempos.
        self.submission(self.exercise, self.student, date(2026, 2, 3), 0, None)
        self.login(self.teacher)
        data = self.history()

        queue = data["totals"]["timings"]["queue"]
        grading = data["totals"]["timings"]["grading"]
        self.assertEqual(queue["samples"], 2)
        self.assertEqual(queue["mean_seconds"], 20.0)
        self.assertEqual(queue["median_seconds"], 20.0)
        self.assertEqual(grading["samples"], 2)
        self.assertEqual(grading["mean_seconds"], 5.0)
        self.assertEqual(grading["median_seconds"], 5.0)

    def test_empty_period_returns_zeros_and_empty_series(self):
        self.login(self.teacher)
        data = self.history(start="2026-03-01", end="2026-03-03")

        self.assertEqual(data["totals"]["submissions"], 0)
        self.assertEqual(data["totals"]["students"], 0)
        self.assertIsNone(data["totals"]["mean"])
        self.assertIsNone(data["totals"]["median"])
        self.assertEqual(data["totals"]["completion_rate"], 0.0)
        self.assertEqual([item["total"] for item in data["by_day"]], [0, 0, 0])
        self.assertEqual(data["by_status"], [])
        self.assertEqual(data["grades"]["samples"], 0)
        self.assertEqual(len(data["grades"]["distribution"]), 10)
        self.assertTrue(
            all(item["count"] == 0 for item in data["grades"]["distribution"])
        )
        # O exercício continua listado, com contagens zeradas.
        row = next(
            item for item in data["by_exercise"] if item["id"] == self.exercise.id
        )
        self.assertEqual(row["submissions"], 0)
        self.assertIsNone(row["mean"])


class HistoryFilterTests(StatisticsTestCase):
    def test_exercise_filter_limits_every_aggregation(self):
        self.submission(
            self.exercise, self.student, date(2026, 2, 2), 5, Decimal("9.00")
        )
        self.submission(
            self.other_exercise, self.student, date(2026, 2, 2), 4, Decimal("3.00")
        )
        self.login(self.teacher)
        data = self.history(exercise=str(self.exercise.id))

        self.assertEqual(data["scope"]["exercise"]["id"], self.exercise.id)
        self.assertEqual(data["totals"]["submissions"], 1)
        self.assertEqual(
            [item["id"] for item in data["by_exercise"]], [self.exercise.id]
        )
        self.assertEqual([item["total"] for item in data["by_day"]].count(1), 1)

    def test_dates_are_inclusive_and_isolate_the_window(self):
        self.submission(
            self.exercise, self.student, date(2026, 1, 31), 5, Decimal("9.00")
        )
        self.submission(
            self.exercise, self.student, date(2026, 2, 1), 5, Decimal("8.00")
        )
        self.submission(
            self.exercise, self.student, date(2026, 2, 10), 5, Decimal("7.00")
        )
        self.submission(
            self.exercise, self.student, date(2026, 2, 11), 5, Decimal("6.00")
        )
        self.login(self.teacher)
        data = self.history(start="2026-02-01", end="2026-02-10")

        self.assertEqual(data["totals"]["submissions"], 2)
        self.assertEqual(
            [item["total"] for item in data["by_day"]],
            [1] + [0] * 8 + [1],
        )

    def test_previous_period_has_the_same_length_and_deltas(self):
        # Janela atual: 2026-02-01..2026-02-10 (10 dias). Anterior: 01-22..01-31.
        self.submission(
            self.exercise, self.student, date(2026, 1, 25), 5, Decimal("4.00")
        )
        self.submission(
            self.exercise, self.second, date(2026, 1, 26), 4, Decimal("4.00")
        )
        self.submission(
            self.exercise, self.student, date(2026, 2, 2), 5, Decimal("8.00")
        )
        self.submission(
            self.other_exercise, self.second, date(2026, 2, 3), 5, Decimal("6.00")
        )
        self.login(self.teacher)
        data = self.history()

        previous = data["previous_period"]
        self.assertEqual(previous["start"], "2026-01-22")
        self.assertEqual(previous["end"], "2026-01-31")
        self.assertEqual(previous["totals"]["submissions"], 2)
        self.assertEqual(previous["totals"]["mean"], 4.0)
        self.assertEqual(data["comparison"]["submissions"]["current"], 2)
        self.assertEqual(data["comparison"]["submissions"]["previous"], 2)
        self.assertEqual(data["comparison"]["submissions"]["delta"], 0)
        self.assertEqual(data["comparison"]["mean"]["delta"], 3.0)
        rows = {item["id"]: item for item in data["by_exercise"]}
        self.assertEqual(rows[self.exercise.id]["previous"]["submissions"], 2)
        self.assertEqual(rows[self.exercise.id]["previous"]["mean"], 4.0)
        self.assertEqual(rows[self.other_exercise.id]["previous"]["submissions"], 0)

    def test_weekly_bucket_uses_mondays_and_fills_every_week(self):
        self.submission(
            self.exercise, self.student, date(2026, 2, 2), 5, Decimal("8.00")
        )
        self.submission(
            self.exercise, self.student, date(2026, 2, 9), 5, Decimal("9.00")
        )
        self.login(self.teacher)
        data = self.history(start="2026-02-02", end="2026-02-15", bucket="week")

        self.assertEqual(data["scope"]["bucket"], "week")
        self.assertEqual(
            [item["date"] for item in data["by_day"]],
            ["2026-02-02", "2026-02-09"],
        )
        self.assertEqual([item["total"] for item in data["by_day"]], [1, 1])

    def test_invalid_filters_are_rejected(self):
        self.login(self.teacher)
        cases = (
            ({"start": "2026-02-30"}, "start"),
            ({"start": "2026-02-10", "end": "2026-02-01"}, "intervalo"),
            ({"start": "2024-01-01", "end": "2026-01-01"}, "366"),
            ({"bucket": "month"}, "bucket"),
            ({"exercise": "abc"}, "exercise"),
            ({"exercise": str(self.old_exercise.id)}, "pertence"),
        )
        for params, fragment in cases:
            with self.subTest(params=params):
                response = self.client.get(SCOPED.format(self.offering.id), params)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(fragment.lower(), response.content.decode().lower())

    def test_admin_global_groups_by_offering_and_period(self):
        self.submission(
            self.exercise, self.student, date(2026, 2, 2), 5, Decimal("9.00")
        )
        self.submission(
            self.other_exercise, self.second, date(2026, 2, 3), 4, Decimal("3.00")
        )
        self.submission(
            self.old_exercise, self.third, date(2025, 11, 20), 5, Decimal("7.00")
        )
        self.login(self.admin)
        data = self.history(path=GLOBAL)

        self.assertIsNone(data["scope"]["offering"])
        self.assertEqual(data["totals"]["submissions"], 2)
        self.assertEqual(
            {item["id"] for item in data["by_offering"]},
            {self.offering.id},
        )
        self.assertEqual(
            {item["period"] for item in data["by_period"]},
            {"2026/1"},
        )
        # O período antigo também aparece quando a janela o inclui.
        wide = self.history(path=GLOBAL, start="2025-11-01", end="2026-02-10")
        self.assertEqual(
            {item["period"] for item in wide["by_period"]},
            {"2025/2", "2026/1"},
        )

    def test_global_view_can_filter_one_offering(self):
        self.submission(
            self.exercise, self.student, date(2026, 2, 2), 5, Decimal("9.00")
        )
        self.submission(
            self.old_exercise, self.third, date(2025, 11, 20), 5, Decimal("7.00")
        )
        self.login(self.admin)
        data = self.history(
            path=GLOBAL,
            offering=str(self.old_offering.id),
            start="2025-11-01",
            end="2026-02-10",
        )

        self.assertEqual(data["scope"]["offering"]["id"], self.old_offering.id)
        self.assertEqual(data["totals"]["submissions"], 1)
        self.assertEqual(data["by_offering"][0]["id"], self.old_offering.id)


class HistoryLimitTests(StatisticsTestCase):
    def test_limit_metadata_is_explicit(self):
        self.login(self.teacher)
        data = self.history()
        self.assertEqual(data["limits"]["max_range_days"], 366)
        self.assertEqual(data["limits"]["max_exercises"], 100)
        self.assertFalse(data["limits"]["truncated"]["exercises"])

    def test_query_count_is_bounded_regardless_of_rows(self):
        for index in range(60):
            self.submission(
                self.exercise,
                self.student,
                date(2026, 2, 1) + timedelta(days=index % 10),
                5,
                Decimal(str((index % 10) + 1)),
            )
        self.login(self.teacher)
        with CaptureQueriesContext(connection) as captured:
            self.history()
        # Poucas consultas agregadas; nunca uma consulta por entrega.
        self.assertLess(len(captured), 25)
