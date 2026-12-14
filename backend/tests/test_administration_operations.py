"""Integração dos endpoints de operação contra o PostgreSQL legado.

A suíte padrão (`pytest -q`) não exige banco: estes casos só rodam quando
`RUNCODES_DB_HOST` aponta para o PostgreSQL de homologação, pois as tabelas
`logs` e `mail_logs` existem apenas no schema legado (models managed=False).
A base de teste já precisa conter o schema legado, por exemplo criada a partir
do dump de homologação. Comando usado na verificação:

    PGPASSWORD=asdasd33 RUNCODES_DB_HOST=127.0.0.1 RUNCODES_DB_PORT=55432 \\
    RUNCODES_DB_PASSWORD=asdasd33 .venv/bin/pytest \\
    tests/test_administration_operations.py -q --reuse-db
"""

import os
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.core.models import (
    LegacyCourse,
    LegacyExercise,
    LegacyLog,
    LegacyMailLog,
    LegacyOffering,
    LegacySubmission,
    LegacyUniversity,
    LegacyUser,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("RUNCODES_DB_HOST"),
    reason="Requer PostgreSQL legado; aponte RUNCODES_DB_* e use --reuse-db.",
)

OPERATION_PATHS = (
    "/api/v1/administration/statistics",
    "/api/v1/administration/logs",
    "/api/v1/administration/mail-logs",
)


class OperationTestCase(TestCase):
    """Base com uma turma, um exercício e contas de cada papel relevante."""

    def setUp(self):
        self.now = timezone.now()
        self.university = LegacyUniversity.objects.create(
            abbreviation="IME", name="Instituto de Matemática", state="SP"
        )
        self.course = LegacyCourse.objects.create(
            code="MAC0110",
            title="Introdução à Computação",
            university_id=self.university.id,
        )
        self.offering = LegacyOffering.objects.create(
            course=self.course,
            year=2026,
            term=1,
            classroom="T1",
            end_date=date.today() + timedelta(days=30),
        )
        self.admin = self.account("admin@example.invalid", "Admin", 3)
        self.teacher = self.account("teacher@example.invalid", "Professor", 2)
        self.student = self.account("student@example.invalid", "Aluna", 0)
        self.exercise = LegacyExercise.objects.create(
            offering=self.offering,
            title="Soma de dois números",
            user_email=self.teacher.email,
            type=1,
            open_date=self.now - timedelta(days=1),
            deadline=self.now + timedelta(days=7),
        )

    @staticmethod
    def account(email, name, role, confirmed=True, password="senha-forte-123"):
        legacy = LegacyUser.objects.create(
            email=email,
            name=name,
            password="legacy-hash",
            type=role,
            creation=timezone.now(),
            confirmed=confirmed,
        )
        get_user_model().objects.create_user(
            username=email, email=email, password=password
        )
        return legacy

    def login(self, account):
        self.client.force_login(get_user_model().objects.get(username=account.email))

    def submission(self, account=None, status=2, score=Decimal("8.50"), **extra):
        return LegacySubmission.objects.create(
            user_email=account or self.student,
            exercise=self.exercise,
            commit_time=extra.pop("commit_time", self.now),
            status=status,
            score=score,
            **extra,
        )


class OperationPermissionTests(OperationTestCase):
    def test_anonymous_cannot_read_operation_endpoints(self):
        for path in OPERATION_PATHS:
            with self.subTest(path=path):
                self.assertIn(self.client.get(path).status_code, (401, 403))

    def test_student_and_teacher_cannot_read_operation_endpoints(self):
        for account in (self.teacher, self.student):
            self.login(account)
            for path in OPERATION_PATHS:
                with self.subTest(account=account.email, path=path):
                    self.assertEqual(self.client.get(path).status_code, 403)

    def test_unconfirmed_administrator_cannot_read_operation_endpoints(self):
        suspended = self.account(
            "suspended@example.invalid", "Suspenso", 3, confirmed=False
        )
        self.login(suspended)
        for path in OPERATION_PATHS:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 403)

    def test_institution_administrator_can_read_operation_endpoints(self):
        self.login(self.admin)
        for path in OPERATION_PATHS:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_operation_endpoints_are_read_only(self):
        self.login(self.admin)
        for path in OPERATION_PATHS:
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path, {}).status_code, 405)
                self.assertEqual(self.client.put(path, {}).status_code, 405)
                self.assertEqual(self.client.delete(path).status_code, 405)


class OperationStatisticsTests(OperationTestCase):
    def test_statistics_aggregate_users_classes_exercises_and_submissions(self):
        newest = self.submission(status=2, score=Decimal("8.50"))
        older = self.submission(
            status=4, score=Decimal("0.00"), commit_time=self.now - timedelta(hours=2)
        )
        oldest = self.submission(
            account=self.teacher,
            status=2,
            score=Decimal("10.00"),
            commit_time=self.now - timedelta(days=3),
        )
        LegacyExercise.objects.create(
            offering=self.offering,
            title="Exercício arquivado",
            user_email=self.teacher.email,
            type=1,
            deadline=self.now + timedelta(days=7),
            removed=True,
        )
        LegacyLog.objects.create(
            user_email=self.student.email,
            datetime=self.now,
            ip="127.0.0.1",
            action="submission.upload",
        )
        LegacyMailLog.objects.create(
            sent_to=self.student.email,
            subject="Boas-vindas",
            message="Corpo do e-mail",
            hash="hash-secreto",
            opened=2,
            sent_date=self.now,
            first_opened_time=self.now,
        )
        LegacyMailLog.objects.create(
            sent_to=self.teacher.email,
            subject="Pendente",
            opened=0,
            sent_date=self.now - timedelta(days=1),
        )

        self.login(self.admin)
        response = self.client.get("/api/v1/administration/statistics")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["users"]["total"], 3)
        self.assertEqual(data["users"]["confirmed"], 3)
        self.assertEqual(data["users"]["administrators"], 1)
        self.assertEqual(
            {row["type"]: row["count"] for row in data["users"]["by_type"]},
            {0: 1, 2: 1, 3: 1},
        )
        self.assertEqual(data["offerings"]["total"], 1)
        self.assertEqual(data["offerings"]["active"], 1)
        self.assertEqual(data["exercises"]["total"], 2)
        self.assertEqual(data["exercises"]["open"], 1)
        self.assertEqual(data["exercises"]["archived"], 1)
        self.assertEqual(data["submissions"]["total"], 3)
        self.assertEqual(
            {row["status"]: row["count"] for row in data["submissions"]["by_status"]},
            {2: 2, 4: 1},
        )
        self.assertEqual(data["submissions"]["last_24h"], 2)
        self.assertEqual(data["submissions"]["last_7d"], 3)
        recent = data["submissions"]["recent"]
        self.assertEqual(
            [item["id"] for item in recent], [newest.id, older.id, oldest.id]
        )
        self.assertEqual(recent[0]["exercise_title"], "Soma de dois números")
        self.assertEqual(recent[0]["offering_id"], self.offering.id)
        self.assertEqual(data["logs"]["total"], 1)
        self.assertEqual(data["logs"]["last_24h"], 1)
        self.assertEqual(data["mail"]["total"], 2)
        self.assertEqual(data["mail"]["opened"], 1)
        self.assertEqual(data["mail"]["unopened"], 1)

    def test_statistics_are_empty_for_a_clean_installation(self):
        LegacySubmission.objects.all().delete()
        LegacyExercise.objects.all().delete()
        LegacyOffering.objects.all().delete()
        LegacyLog.objects.all().delete()
        LegacyMailLog.objects.all().delete()

        self.login(self.admin)
        data = self.client.get("/api/v1/administration/statistics").json()

        self.assertEqual(data["submissions"]["total"], 0)
        self.assertEqual(data["submissions"]["by_status"], [])
        self.assertEqual(data["submissions"]["recent"], [])
        self.assertEqual(data["exercises"]["total"], 0)
        self.assertEqual(data["offerings"]["total"], 0)
        self.assertEqual(data["logs"]["total"], 0)
        self.assertEqual(data["mail"]["total"], 0)


class AuditLogTests(OperationTestCase):
    def setUp(self):
        super().setUp()
        self.older = LegacyLog.objects.create(
            user_email=self.student.email,
            datetime=self.now - timedelta(hours=2),
            ip="10.0.0.1",
            action="auth.login",
        )
        self.newer = LegacyLog.objects.create(
            user_email=self.teacher.email,
            datetime=self.now - timedelta(hours=1),
            ip="10.0.0.2",
            action="submission.upload",
        )
        self.newest = LegacyLog.objects.create(
            user_email=self.student.email,
            datetime=self.now,
            ip="10.0.0.3",
            action="submission.upload",
        )
        self.login(self.admin)

    def get(self, query=""):
        return self.client.get(f"/api/v1/administration/logs{query}")

    def test_logs_are_paginated_newest_first(self):
        response = self.get("?page_size=2")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["count"], 3)
        self.assertEqual(len(data["results"]), 2)
        self.assertIsNotNone(data["next"])
        self.assertIsNone(data["previous"])
        self.assertEqual(
            [row["id"] for row in data["results"]], [self.newest.id, self.newer.id]
        )

        second = self.get("?page_size=2&page=2").json()
        self.assertEqual([row["id"] for row in second["results"]], [self.older.id])
        self.assertIsNone(second["next"])

    def test_logs_filter_by_user_and_action(self):
        by_user = self.get("?user_email=student@").json()
        self.assertEqual(by_user["count"], 2)
        self.assertEqual(
            {row["id"] for row in by_user["results"]}, {self.newest.id, self.older.id}
        )

        by_action = self.get("?action=login").json()
        self.assertEqual(by_action["count"], 1)
        self.assertEqual(by_action["results"][0]["id"], self.older.id)

        combined = self.get("?user_email=teacher@&action=login").json()
        self.assertEqual(combined["count"], 0)
        self.assertEqual(combined["results"], [])

    def test_logs_reject_oversized_filters(self):
        response = self.get(f"?user_email={'a' * 256}")
        self.assertEqual(response.status_code, 400)


class MailLogTests(OperationTestCase):
    def setUp(self):
        super().setUp()
        self.opened = LegacyMailLog.objects.create(
            sent_to=self.student.email,
            subject="Seu convite",
            message="Link com token secreto",
            hash="abc123hash",
            opened=3,
            sent_date=self.now - timedelta(days=2),
            first_opened_time=self.now - timedelta(days=1),
        )
        self.unopened = LegacyMailLog.objects.create(
            sent_to=self.teacher.email,
            subject="Aviso de prazo",
            message="Outro corpo com token",
            hash="def456hash",
            opened=0,
            sent_date=self.now - timedelta(days=1),
        )
        self.login(self.admin)

    def get(self, query=""):
        return self.client.get(f"/api/v1/administration/mail-logs{query}")

    def test_mail_logs_show_history_without_body_hash_or_credentials(self):
        data = self.get().json()

        self.assertEqual(data["count"], 2)
        self.assertEqual(
            [row["id"] for row in data["results"]], [self.unopened.id, self.opened.id]
        )
        row = data["results"][1]
        self.assertEqual(
            set(row),
            {"id", "sent_to", "subject", "sent_date", "opened", "first_opened_time"},
        )
        self.assertEqual(row["sent_to"], self.student.email)
        self.assertEqual(row["subject"], "Seu convite")
        self.assertEqual(row["opened"], 3)
        self.assertNotIn("message", row)
        self.assertNotIn("hash", row)
        self.assertNotIn("Link com token secreto", self.get().content.decode())

    def test_mail_logs_filter_by_recipient_and_open_state(self):
        by_recipient = self.get("?sent_to=student@").json()
        self.assertEqual(by_recipient["count"], 1)
        self.assertEqual(by_recipient["results"][0]["id"], self.opened.id)

        opened = self.get("?opened=1").json()
        self.assertEqual(opened["count"], 1)
        self.assertEqual(opened["results"][0]["id"], self.opened.id)

        unopened = self.get("?opened=0").json()
        self.assertEqual(unopened["count"], 1)
        self.assertEqual(unopened["results"][0]["id"], self.unopened.id)

        self.assertEqual(self.get("?opened=talvez").status_code, 400)

    def test_mail_logs_default_page_size_and_bounds(self):
        data = self.get("?page_size=500").json()
        self.assertEqual(len(data["results"]), 2)
        self.assertEqual(self.get("?page=0").status_code, 404)
