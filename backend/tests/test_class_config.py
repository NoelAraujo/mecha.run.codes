"""Contratos de configuração da turma: exclusão segura e e-mail/outbox.

A exclusão nunca deve apagar entregas por cascata: se qualquer exercício da
turma tiver ``commits``, a API responde 409 e não altera nada. Sem entregas, a
turma é removida em uma transação, incluindo matrículas, exercícios e vínculos.

O envio de e-mail para a turma passa por uma tabela de outbox própria. Sem SMTP
configurado, a mensagem fica ``pending`` e **não** é enviada. Com o backend de
memória (``locmem``) do Django, o envio é exercitado e a mensagem fica ``sent``.
Nenhum SMTP real é contatado por esta suíte.

As tabelas legadas são ``managed=False``; o banco de teste precisa do schema
legado, como em ``tests/test_administration_operations.py``:

    PGPASSWORD=asdasd33 RUNCODES_DB_HOST=127.0.0.1 RUNCODES_DB_PORT=55432 \\
    RUNCODES_DB_PASSWORD=asdasd33 .venv/bin/pytest \\
    tests/test_class_config.py -q --reuse-db
"""

import os
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.core.models import (
    LegacyAlert,
    LegacyAllowedFile,
    LegacyCaseResult,
    LegacyCompilationFile,
    LegacyCourse,
    LegacyEnrollment,
    LegacyExercise,
    LegacyExerciseAllowedFile,
    LegacyExerciseCase,
    LegacyExerciseCaseFile,
    LegacyOffering,
    LegacySubmission,
    LegacyUniversity,
    LegacyUser,
    OfferingMail,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("RUNCODES_DB_HOST"),
    reason="Requer PostgreSQL legado; aponte RUNCODES_DB_* e use --reuse-db.",
)

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
LOCMEM_BACKEND = "django.core.mail.backends.locmem.EmailBackend"


class ClassConfigTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        """Create the legacy tables this contract deletes from.

        The reusable test database used by the migration suite does not always
        carry the full legacy schema, so create the missing tables with the
        schema editor (as ``tests/test_identity_profile.py`` does). DDL runs
        inside the class transaction and is rolled back with it.
        """
        super().setUpClass()
        existing = set(connection.introspection.table_names())
        missing = [
            model
            for model in (
                LegacyAlert,
                LegacyExerciseCase,
                LegacyCompilationFile,
                LegacyCaseResult,
                LegacyExerciseCaseFile,
            )
            if model._meta.db_table not in existing
        ]
        if missing:
            with connection.schema_editor() as editor:
                for model in missing:
                    editor.create_model(model)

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
            term=2,
            classroom="Turma A",
            end_date=date.today() + timedelta(days=30),
            visible_to_enroll=True,
            enrollment_code="TABC123",
        )
        self.admin = self.account("admin@example.invalid", "Admin", 3)
        self.teacher = self.account("teacher@example.invalid", "Professor", 2)
        self.monitor = self.account("monitor@example.invalid", "Monitora", 1)
        self.student = self.account("student@example.invalid", "Aluna", 0)
        self.outside = self.account("outside@example.invalid", "Fora", 0)
        self.enroll(self.teacher, 2)
        self.enroll(self.monitor, 1)
        self.enroll(self.student, 0)
        self.exercise = LegacyExercise.objects.create(
            offering=self.offering,
            title="Soma de dois números",
            description="Leia dois inteiros.",
            user_email=self.teacher.email,
            type=1,
            open_date=self.now - timedelta(days=1),
            deadline=self.now + timedelta(days=7),
            removed=False,
            ghost=False,
        )

    @staticmethod
    def account(email, name, role, confirmed=True):
        legacy = LegacyUser.objects.create(
            email=email,
            name=name,
            password="legacy",
            type=role,
            creation=timezone.now(),
            confirmed=confirmed,
        )
        get_user_model().objects.create_user(
            username=email, email=email, password="senha-forte-123"
        )
        return legacy

    def enroll(self, account, role, banned=False):
        return LegacyEnrollment.objects.create(
            offering=self.offering,
            user_email=account,
            role=role,
            banned=banned,
        )

    def client_for(self, account):
        from django.test import Client

        client = Client()
        client.force_login(get_user_model().objects.get(username=account.email))
        return client

    def delete_url(self, offering=None):
        offering = offering or self.offering
        return f"/api/v1/teaching/offerings/{offering.pk}"

    def mail_url(self, offering=None):
        offering = offering or self.offering
        return f"/api/v1/offerings/{offering.pk}/teaching/mail"

    def delete(self, account=None, offering=None, confirmation=None):
        offering = offering or self.offering
        payload = {}
        if confirmation is not None:
            payload["confirmation"] = confirmation
        return self.client_for(account or self.teacher).delete(
            self.delete_url(offering),
            payload,
            content_type="application/json",
        )

    def post_mail(self, account=None, offering=None, **payload):
        body = {"subject": "Aviso da turma", "message": "A prova foi adiada."}
        body.update(payload)
        return self.client_for(account or self.teacher).post(
            self.mail_url(offering),
            body,
            content_type="application/json",
        )


class OfferingDeleteTests(ClassConfigTestCase):
    def test_teacher_deletes_empty_offering_and_links_in_one_transaction(self):
        case = LegacyExerciseCase.objects.create(
            exercise=self.exercise,
            input="1 2\n",
            input_type=1,
            output="3\n",
            output_type=1,
            maxmemsize=1024,
            cputime=2,
            stacksize=1024,
            file_size=4,
        )
        allowed = LegacyAllowedFile.objects.create(
            name="Python", extension="py", available=True
        )
        LegacyExerciseAllowedFile.objects.create(
            exercise=self.exercise, allowed_file=allowed
        )
        LegacyAlert.objects.create(
            type=1,
            offering=self.offering,
            recipients=1,
            user_email=self.teacher,
            valid=date.today() + timedelta(days=1),
            title="Aviso",
            message="Aula adiada",
        )

        response = self.delete(self.teacher, confirmation=f"T{self.offering.pk}")

        assert response.status_code == 204, response.content
        assert not LegacyOffering.objects.filter(pk=self.offering.pk).exists()
        assert not LegacyEnrollment.objects.filter(
            offering_id=self.offering.pk
        ).exists()
        assert not LegacyExercise.objects.filter(pk=self.exercise.pk).exists()
        assert not LegacyExerciseCase.objects.filter(pk=case.pk).exists()
        assert not LegacyExerciseAllowedFile.objects.filter(
            exercise_id=self.exercise.pk
        ).exists()
        assert not LegacyAlert.objects.filter(offering_id=self.offering.pk).exists()

    def test_other_offering_records_are_untouched(self):
        other = LegacyOffering.objects.create(
            course=self.course,
            year=2026,
            term=2,
            classroom="Turma B",
            end_date=date.today() + timedelta(days=30),
        )
        other_exercise = LegacyExercise.objects.create(
            offering=other,
            title="Outro exercício",
            user_email=self.teacher.email,
            type=1,
            open_date=self.now - timedelta(days=1),
            deadline=self.now + timedelta(days=7),
        )
        other_submission = LegacySubmission.objects.create(
            user_email=self.student,
            exercise=other_exercise,
            commit_time=self.now,
            status=5,
            score=10,
        )

        response = self.delete(self.teacher, confirmation=f"T{self.offering.pk}")

        assert response.status_code == 204, response.content
        assert LegacyOffering.objects.filter(pk=other.pk).exists()
        assert LegacyExercise.objects.filter(pk=other_exercise.pk).exists()
        assert LegacySubmission.objects.filter(pk=other_submission.pk).exists()

    def test_deliveries_block_deletion_with_409_and_nothing_is_deleted(self):
        submission = LegacySubmission.objects.create(
            user_email=self.student,
            exercise=self.exercise,
            commit_time=self.now,
            status=5,
            score=10,
        )

        response = self.delete(self.teacher, confirmation=f"T{self.offering.pk}")

        assert response.status_code == 409, response.content
        data = response.json()
        assert data["deliveries"] == 1
        assert "entrega" in data["detail"].lower()
        assert "nada foi apagado" in data["detail"].lower()
        assert LegacyOffering.objects.filter(pk=self.offering.pk).exists()
        assert LegacyEnrollment.objects.filter(offering_id=self.offering.pk).exists()
        assert LegacyExercise.objects.filter(pk=self.exercise.pk).exists()
        assert LegacySubmission.objects.filter(pk=submission.pk).exists()

    def test_archived_exercise_deliveries_also_block_deletion(self):
        LegacyExercise.objects.filter(pk=self.exercise.pk).update(removed=True)
        LegacySubmission.objects.create(
            user_email=self.student,
            exercise=self.exercise,
            commit_time=self.now,
            status=5,
            score=10,
        )

        response = self.delete(self.teacher, confirmation=f"T{self.offering.pk}")

        assert response.status_code == 409, response.content
        assert LegacyOffering.objects.filter(pk=self.offering.pk).exists()

    def test_typed_confirmation_is_required(self):
        for confirmation in (None, "", "T0", "outra turma"):
            with self.subTest(confirmation=confirmation):
                response = self.delete(self.teacher, confirmation=confirmation)
                assert response.status_code == 400, response.content
                assert "confirmation" in response.json()
                assert LegacyOffering.objects.filter(pk=self.offering.pk).exists()

        accepted = self.delete(self.teacher, confirmation=f"t{self.offering.pk}")
        assert accepted.status_code == 204, accepted.content

    def test_only_teacher_or_admin_can_delete(self):
        for account in (self.student, self.monitor):
            with self.subTest(role=account.type):
                response = self.delete(account, confirmation=f"T{self.offering.pk}")
                assert response.status_code == 403, response.content
                assert LegacyOffering.objects.filter(pk=self.offering.pk).exists()

        outsider = self.client_for(self.outside)
        response = outsider.delete(
            self.delete_url(),
            {"confirmation": f"T{self.offering.pk}"},
            content_type="application/json",
        )
        assert response.status_code == 404, response.content
        assert LegacyOffering.objects.filter(pk=self.offering.pk).exists()

        admin = self.delete(self.admin, confirmation=f"T{self.offering.pk}")
        assert admin.status_code == 204, admin.content

    def test_failure_after_partial_deletes_rolls_back(self):
        from apps.core import teaching

        with (
            patch.object(
                teaching.LegacyOffering, "delete", side_effect=RuntimeError("falha")
            ),
            self.assertRaises(RuntimeError),
        ):
            self.delete(self.teacher, confirmation=f"T{self.offering.pk}")

        assert LegacyOffering.objects.filter(pk=self.offering.pk).exists()
        assert LegacyEnrollment.objects.filter(offering_id=self.offering.pk).exists()
        assert LegacyExercise.objects.filter(pk=self.exercise.pk).exists()

    def test_offering_settings_explain_what_would_be_deleted(self):
        client = self.client_for(self.teacher)
        data = client.get(f"/api/v1/teaching/offerings/{self.offering.pk}").json()
        assert data["delete_confirmation"] == f"T{self.offering.pk}"
        assert data["can_delete"] is True
        assert data["deliveries"] == 0

        LegacySubmission.objects.create(
            user_email=self.student,
            exercise=self.exercise,
            commit_time=self.now,
            status=5,
            score=10,
        )
        data = client.get(f"/api/v1/teaching/offerings/{self.offering.pk}").json()
        assert data["can_delete"] is False
        assert data["deliveries"] == 1


class ClassMailTests(ClassConfigTestCase):
    def test_without_smtp_records_pending_and_does_not_send(self):
        with (
            override_settings(EMAIL_BACKEND=SMTP_BACKEND, RUNCODES_SMTP_ENABLED=False),
            patch("apps.core.teaching_mail.send_mail") as send,
        ):
            response = self.post_mail(self.teacher)

        assert response.status_code == 201, response.content
        data = response.json()
        assert data["status"] == "pending"
        assert data["smtp_configured"] is False
        assert data["delivery_backend"] is None
        assert "SMTP não configurado" in data["detail"]
        send.assert_not_called()

        record = OfferingMail.objects.get(pk=data["id"])
        assert record.status == OfferingMail.Status.PENDING
        assert record.sent_at is None
        assert set(record.recipients) == {
            self.teacher.email,
            self.monitor.email,
            self.student.email,
        }

    def test_locmem_backend_sends_and_marks_sent(self):
        with override_settings(
            EMAIL_BACKEND=LOCMEM_BACKEND, RUNCODES_SMTP_ENABLED=False
        ):
            response = self.post_mail(
                self.teacher, subject="Prova adiada", message="A prova será na sexta."
            )

        assert response.status_code == 201, response.content
        data = response.json()
        assert data["status"] == "sent"
        assert data["delivery_backend"] == "locmem"
        assert data["smtp_configured"] is False
        assert len(mail.outbox) == 3
        assert {message.to[0] for message in mail.outbox} == {
            self.teacher.email,
            self.monitor.email,
            self.student.email,
        }
        for delivered in mail.outbox:
            assert "Prova adiada" in delivered.subject
            assert "Introdução à Computação" in delivered.subject
            assert delivered.body == "A prova será na sexta."
        record = OfferingMail.objects.get(pk=data["id"])
        assert record.status == OfferingMail.Status.SENT
        assert record.sent_at is not None

    def test_backend_failure_is_recorded_as_failed(self):
        with (
            override_settings(EMAIL_BACKEND=LOCMEM_BACKEND),
            patch(
                "apps.core.teaching_mail.send_mail",
                side_effect=OSError("conexão recusada"),
            ),
        ):
            response = self.post_mail(self.teacher)

        assert response.status_code == 201, response.content
        data = response.json()
        assert data["status"] == "failed"
        assert "conexão recusada" in data["detail"]
        record = OfferingMail.objects.get(pk=data["id"])
        assert record.status == OfferingMail.Status.FAILED
        assert "conexão recusada" in record.error
        assert record.sent_at is None

    def test_console_backend_is_not_treated_as_delivery(self):
        with (
            override_settings(
                EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
                RUNCODES_SMTP_ENABLED=False,
            ),
            patch("apps.core.teaching_mail.send_mail") as send,
        ):
            response = self.post_mail(self.teacher)

        assert response.status_code == 201, response.content
        data = response.json()
        assert data["status"] == "pending"
        assert data["delivery_backend"] is None
        send.assert_not_called()

    def test_explicit_smtp_host_is_reported_and_sent(self):
        with (
            override_settings(EMAIL_BACKEND=SMTP_BACKEND, RUNCODES_SMTP_ENABLED=True),
            patch("apps.core.teaching_mail.send_mail") as send,
        ):
            response = self.post_mail(self.teacher)

        assert response.status_code == 201, response.content
        data = response.json()
        assert data["smtp_configured"] is True
        assert data["delivery_backend"] == "smtp"
        assert data["status"] == "sent"
        assert send.call_count == 3
        assert {call.args[3][0] for call in send.call_args_list} == {
            self.teacher.email,
            self.monitor.email,
            self.student.email,
        }

    def test_banned_and_legacy_test_accounts_are_not_recipients(self):
        banned = self.account("banned@example.invalid", "Bloqueada", 0)
        self.enroll(banned, 0, banned=True)
        legacy_test = self.account("aluno@test.run.codes", "Teste", 0)
        self.enroll(legacy_test, 0)

        with override_settings(EMAIL_BACKEND=LOCMEM_BACKEND):
            response = self.post_mail(self.teacher)

        assert response.status_code == 201, response.content
        recipients = set(response.json()["recipients"])
        assert recipients == {
            self.teacher.email,
            self.monitor.email,
            self.student.email,
        }
        assert banned.email not in recipients
        assert legacy_test.email not in recipients

    def test_empty_recipient_list_is_rejected_without_outbox_row(self):
        LegacyEnrollment.objects.all().delete()
        with override_settings(EMAIL_BACKEND=LOCMEM_BACKEND):
            # An administrator keeps access without being enrolled.
            response = self.post_mail(self.admin)

        assert response.status_code == 400, response.content
        assert "destinat" in response.json()["detail"].lower()
        assert OfferingMail.objects.count() == 0

    def test_subject_and_message_are_required(self):
        for payload in (
            {"subject": ""},
            {"message": ""},
            {"subject": "uma linha\noutra"},
        ):
            with self.subTest(payload=payload):
                response = self.post_mail(self.teacher, **payload)
                assert response.status_code == 400, response.content
                assert OfferingMail.objects.count() == 0

    def test_outbox_listing_reports_smtp_state_and_permissions(self):
        with override_settings(EMAIL_BACKEND=LOCMEM_BACKEND):
            self.post_mail(self.teacher, subject="Primeira")

        teacher = self.client_for(self.teacher).get(self.mail_url())
        assert teacher.status_code == 200, teacher.content
        data = teacher.json()
        assert data["smtp_configured"] is False
        assert data["delivery_backend"] == "locmem"
        assert [item["subject"] for item in data["items"]] == [
            OfferingMail.objects.get().subject
        ]
        assert data["items"][0]["recipients"]

        for account in (self.student, self.monitor):
            with self.subTest(role=account.type):
                denied = self.client_for(account).get(self.mail_url())
                assert denied.status_code == 403, denied.content

        outsider = self.client_for(self.outside).get(self.mail_url())
        assert outsider.status_code == 404, outsider.content

    def test_students_and_monitors_cannot_send(self):
        for account in (self.student, self.monitor):
            with self.subTest(role=account.type):
                denied = self.post_mail(account)
                assert denied.status_code == 403, denied.content
        assert OfferingMail.objects.count() == 0
