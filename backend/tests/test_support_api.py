"""Integração de FAQ, tickets e avisos contra o PostgreSQL legado.

O usuário de teste do projeto não pode criar bancos e as tabelas ``questions``,
``tickets`` e ``alerts`` são gerenciadas pelo legado. Por isso estes testes são
opt-in: rode-os apenas numa base de homologação, com uma transação que sempre
sofre rollback.

    RUNCODES_DB_HOST=127.0.0.1 RUNCODES_DB_PORT=55432 \
    RUNCODES_DB_PASSWORD=... RUNCODES_SUPPORT_DB_TESTS=1 \
    .venv/bin/python -m pytest tests/test_support_api.py -q
"""

import json
import os
import uuid
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import Client
from django.utils import timezone

from apps.core.models import (
    LegacyAlert,
    LegacyCourse,
    LegacyEnrollment,
    LegacyOffering,
    LegacyQuestion,
    LegacyUser,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("RUNCODES_SUPPORT_DB_TESTS") != "1",
    reason="Defina RUNCODES_SUPPORT_DB_TESTS=1 para usar o PostgreSQL de homologação.",
)


def _legacy_account(email, role):
    LegacyUser.objects.create(
        email=email,
        name=f"Suporte {role}",
        password="x" * 40,
        type=role,
        creation=timezone.now(),
        confirmed=True,
    )
    return get_user_model().objects.create_user(
        username=email, email=email, password="support-test-password"
    )


@pytest.fixture
def support_db(django_db_blocker):
    """Executa o teste numa transação desfeita ao final.

    Não usa o marcador ``django_db`` porque o banco de teste seria criado do
    zero e não teria as tabelas legadas. O acesso é liberado explicitamente e
    tudo o que o teste gravar é revertido.
    """
    with django_db_blocker.unblock(), transaction.atomic():
        try:
            yield
        finally:
            transaction.set_rollback(True)


@pytest.fixture
def support(support_db):
    suffix = uuid.uuid4().hex[:10]
    admin_email = f"support-admin-{suffix}@example.invalid"
    student_email = f"support-student-{suffix}@example.invalid"
    other_email = f"support-other-{suffix}@example.invalid"

    admin = _legacy_account(admin_email, 3)
    student = _legacy_account(student_email, 0)
    other = _legacy_account(other_email, 0)

    course = LegacyCourse.objects.create(
        code=f"SUP{suffix[:4].upper()}", title="Suporte", university_id=1
    )
    offering = LegacyOffering.objects.create(
        course=course,
        year=2026,
        term=1,
        classroom="A",
        end_date=date(2026, 12, 31),
        visible_to_enroll=True,
        enrollment_code=suffix[:8],
        max_students=10,
        max_exercises=10,
    )

    def client_for(user):
        client = Client()
        client.force_login(user)
        return client

    anonymous = Client()
    return SimpleNamespace(
        admin_email=admin_email,
        student_email=student_email,
        other_email=other_email,
        offering=offering,
        admin_client=client_for(admin),
        student_client=client_for(student),
        other_client=client_for(other),
        anonymous=anonymous,
    )


def _post(client, path, payload):
    return client.post(path, json.dumps(payload), content_type="application/json")


def _patch(client, path, payload):
    return client.patch(path, json.dumps(payload), content_type="application/json")


class TestFaqApi:
    def test_read_is_public_and_only_admin_writes(self, support):
        question = LegacyQuestion.objects.create(
            title="Como enviar?", text="Use a tela do exercício.", tags="envio"
        )

        response = support.anonymous.get("/api/v1/faq")
        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == [question.id]
        searched = support.anonymous.get("/api/v1/faq?search=envio")
        assert [item["id"] for item in searched.json()] == [question.id]
        assert support.anonymous.get(f"/api/v1/faq/{question.id}").status_code == 200
        assert support.anonymous.get("/api/v1/faq/999999").status_code == 404

        payload = {"title": "Nova", "text": "Resposta", "tags": "ajuda"}
        assert _post(support.student_client, "/api/v1/faq", payload).status_code == 403

        created = _post(support.admin_client, "/api/v1/faq", payload)
        assert created.status_code == 201
        assert created.json()["title"] == "Nova"

        assert (
            _patch(
                support.student_client, f"/api/v1/faq/{question.id}", {"title": "x"}
            ).status_code
            == 403
        )
        edited = _patch(
            support.admin_client, f"/api/v1/faq/{question.id}", {"title": "Atualizada"}
        )
        assert edited.status_code == 200
        assert edited.json()["title"] == "Atualizada"

        assert (
            support.admin_client.delete(f"/api/v1/faq/{question.id}").status_code == 204
        )
        assert support.anonymous.get(f"/api/v1/faq/{question.id}").status_code == 404


class TestTicketApi:
    def test_student_only_sees_own_tickets_and_admin_manages_all(self, support):
        first = _post(
            support.student_client,
            "/api/v1/tickets",
            {"type": 2, "priority": 2, "message": "Não consigo enviar."},
        )
        assert first.status_code == 201
        first_body = first.json()
        assert first_body["users_email"] == support.student_email
        assert first_body["status"] == 0
        assert first_body["solved"] is False

        second = _post(
            support.other_client,
            "/api/v1/tickets",
            {"type": 0, "message": "Erro no navegador."},
        )
        assert second.status_code == 201
        second_body = second.json()

        listed = support.student_client.get("/api/v1/tickets")
        assert listed.status_code == 200
        assert {item["id"] for item in listed.json()} == {first_body["id"]}
        assert all(
            item["users_email"] == support.student_email for item in listed.json()
        )

        assert (
            support.student_client.get(
                f"/api/v1/tickets/{second_body['id']}"
            ).status_code
            == 404
        )
        assert (
            _patch(
                support.student_client,
                f"/api/v1/tickets/{first_body['id']}",
                {"status": 1},
            ).status_code
            == 403
        )

        all_tickets = support.admin_client.get("/api/v1/tickets")
        assert all_tickets.status_code == 200
        assert {item["id"] for item in all_tickets.json()} >= {
            first_body["id"],
            second_body["id"],
        }

        answered = _patch(
            support.admin_client,
            f"/api/v1/tickets/{first_body['id']}",
            {
                "status": 1,
                "solved": True,
                "priority": 0,
                "message": "Não consigo enviar.\n\nResposta: reenvie o arquivo.",
            },
        )
        assert answered.status_code == 200
        assert answered.json()["status"] == 1
        assert answered.json()["solved"] is True
        assert answered.json()["priority"] == 0
        assert "Resposta:" in answered.json()["message"]

        closed = support.admin_client.post(f"/api/v1/tickets/{second_body['id']}/close")
        assert closed.status_code == 200
        assert closed.json()["status"] == 1

        solved = support.admin_client.post(f"/api/v1/tickets/{second_body['id']}/solve")
        assert solved.status_code == 200
        assert solved.json()["solved"] is True

        assert (
            support.student_client.post(
                f"/api/v1/tickets/{second_body['id']}/close"
            ).status_code
            == 403
        )
        assert support.anonymous.get("/api/v1/tickets").status_code == 403

    def test_unconfirmed_account_cannot_open_ticket(self, support):
        LegacyUser.objects.filter(email=support.student_email).update(confirmed=False)
        response = _post(
            support.student_client,
            "/api/v1/tickets",
            {"type": 0, "message": "Ajuda"},
        )
        assert response.status_code == 404


class TestAlertApi:
    def test_student_only_sees_alerts_for_their_role_and_offering(self, support):
        today = timezone.localdate()
        LegacyEnrollment.objects.create(
            offering=support.offering,
            user_email_id=support.student_email,
            role=0,
            banned=False,
        )
        other_offering = LegacyOffering.objects.create(
            course=support.offering.course,
            year=2026,
            term=1,
            classroom="B",
            end_date=date(2026, 12, 31),
            visible_to_enroll=True,
            enrollment_code="othercode",
            max_students=10,
            max_exercises=10,
        )
        alerts = [
            LegacyAlert.objects.create(
                type=0,
                offering_id=offering_id,
                recipients=recipients,
                user_email_id=support.admin_email,
                valid=today + timedelta(days=1),
                title=title,
                message=title,
            )
            for offering_id, recipients, title in (
                (support.offering.id, 0, "Minha turma"),
                (support.offering.id, 2, "Professores"),
                (other_offering.id, 0, "Outra turma"),
                (None, 2, "Aviso global de professores"),
            )
        ]

        listing = support.student_client.get("/api/v1/alerts")
        assert listing.status_code == 200
        assert [item["id"] for item in listing.json()] == [alerts[0].id]
        assert (
            support.student_client.get(f"/api/v1/alerts/{alerts[0].id}").status_code
            == 200
        )
        for alert in alerts[1:]:
            assert (
                support.student_client.get(f"/api/v1/alerts/{alert.id}").status_code
                == 404
            )

    def test_scoped_alert_uses_enrollment_role(self, support):
        enrollment = LegacyEnrollment.objects.create(
            offering=support.offering, user_email_id=support.student_email, role=1
        )
        alert = LegacyAlert.objects.create(
            type=0,
            offering=support.offering,
            recipients=1,
            user_email_id=support.admin_email,
            valid=timezone.localdate(),
            title="Monitores",
            message="Aviso da turma.",
        )
        path = f"/api/v1/alerts/{alert.pk}"
        assert support.student_client.get(path).status_code == 200
        assert alert.pk in {
            item["id"] for item in support.student_client.get("/api/v1/alerts").json()
        }
        enrollment.banned = True
        enrollment.save(update_fields=["banned"])
        assert support.student_client.get(path).status_code == 404

    def test_admin_crud_and_authenticated_validity_filter(self, support):
        LegacyEnrollment.objects.create(
            offering=support.offering, user_email_id=support.student_email, role=0
        )
        expired = LegacyAlert.objects.create(
            type=0,
            offering_id=None,
            recipients=0,
            user_email_id=support.admin_email,
            valid=timezone.localdate() - timedelta(days=1),
            title="Antigo",
            message="Aviso vencido.",
        )

        assert support.anonymous.get("/api/v1/alerts").status_code == 403
        assert (
            _post(
                support.student_client,
                "/api/v1/alerts",
                {
                    "type": 0,
                    "recipients": 0,
                    "title": "Novo",
                    "message": "Aviso.",
                    "valid": str(timezone.localdate() + timedelta(days=7)),
                },
            ).status_code
            == 403
        )

        created = _post(
            support.admin_client,
            "/api/v1/alerts",
            {
                "type": 2,
                "recipients": 0,
                "offering_id": support.offering.id,
                "title": "Manutenção",
                "message": "O envio ficará indisponível.",
                "valid": str(timezone.localdate() + timedelta(days=7)),
            },
        )
        assert created.status_code == 201
        body = created.json()
        assert body["user_email"] == support.admin_email
        assert body["offering_id"] == support.offering.id

        student_alerts = support.student_client.get("/api/v1/alerts")
        assert student_alerts.status_code == 200
        assert {item["id"] for item in student_alerts.json()} == {body["id"]}

        admin_alerts = support.admin_client.get("/api/v1/alerts")
        assert admin_alerts.status_code == 200
        assert {item["id"] for item in admin_alerts.json()} >= {
            body["id"],
            expired.id,
        }

        assert (
            support.student_client.get(f"/api/v1/alerts/{expired.id}").status_code
            == 404
        )
        assert (
            support.admin_client.get(f"/api/v1/alerts/{expired.id}").status_code == 200
        )

        edited = _patch(
            support.admin_client,
            f"/api/v1/alerts/{body['id']}",
            {"title": "Manutenção programada", "type": 1},
        )
        assert edited.status_code == 200
        assert edited.json()["title"] == "Manutenção programada"
        assert edited.json()["type"] == 1

        assert (
            support.admin_client.delete(f"/api/v1/alerts/{body['id']}").status_code
            == 204
        )
        assert (
            support.admin_client.get(f"/api/v1/alerts/{body['id']}").status_code == 404
        )
