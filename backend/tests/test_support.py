"""Contratos de FAQ, tickets e avisos que não dependem do PostgreSQL.

A cobertura de autorização e persistência com as tabelas legadas fica em
``test_support_api.py``, habilitada por ``RUNCODES_SUPPORT_DB_TESTS=1``.
"""

from datetime import date, datetime

from django.test import SimpleTestCase
from django.urls import resolve
from rest_framework.test import APIRequestFactory

from apps.core.models import LegacyAlert, LegacyQuestion, LegacyTicket, LegacyUser
from apps.core.support import (
    AlertData,
    AlertDetail,
    AlertListCreate,
    QuestionData,
    QuestionDetail,
    QuestionListCreate,
    TicketCreateData,
    TicketData,
    TicketDetail,
    TicketListCreate,
    TicketUpdateData,
)


class QuestionContractTests(SimpleTestCase):
    def test_question_requires_title_text_and_tags(self):
        for payload in (
            {"title": "", "text": "Enunciado", "tags": "basico"},
            {"title": "Como enviar?", "text": "", "tags": "basico"},
            {"title": "Como enviar?", "text": "Enunciado"},
        ):
            with self.subTest(payload=payload):
                self.assertFalse(QuestionData(data=payload).is_valid())

    def test_question_limits_follow_the_legacy_columns(self):
        self.assertFalse(
            QuestionData(
                data={"title": "t" * 351, "text": "Enunciado", "tags": "basico"}
            ).is_valid()
        )
        self.assertFalse(
            QuestionData(
                data={"title": "Como enviar?", "text": "Enunciado", "tags": "t" * 351}
            ).is_valid()
        )
        valid = QuestionData(
            data={"title": "Como enviar?", "text": "Enunciado", "tags": "envio"}
        )
        self.assertTrue(valid.is_valid(), valid.errors)

    def test_null_legacy_question_text_is_serialized_as_empty_string(self):
        question = LegacyQuestion(id=8, title=None, text=None, tags=None)
        self.assertEqual(
            QuestionData(question).data,
            {"id": 8, "title": "", "text": "", "tags": ""},
        )

    def test_question_serializes_the_legacy_columns(self):
        question = LegacyQuestion(
            id=7, title="Como enviar?", text="Texto", tags="envio"
        )
        self.assertEqual(
            QuestionData(question).data,
            {"id": 7, "title": "Como enviar?", "text": "Texto", "tags": "envio"},
        )


class TicketContractTests(SimpleTestCase):
    def test_student_payload_only_accepts_type_priority_and_message(self):
        data = TicketCreateData(
            data={"type": 2, "priority": 1, "message": "Não consigo enviar."}
        )
        self.assertTrue(data.is_valid(), data.errors)
        self.assertEqual(set(data.validated_data), {"type", "priority", "message"})

    def test_priority_defaults_to_normal(self):
        data = TicketCreateData(data={"type": 0, "message": "Ajuda"})
        self.assertTrue(data.is_valid(), data.errors)
        self.assertEqual(data.validated_data["priority"], 2)

    def test_invalid_type_priority_or_message_is_rejected(self):
        for payload in (
            {"type": 4, "priority": 2, "message": "Ajuda"},
            {"type": 0, "priority": 5, "message": "Ajuda"},
            {"type": 0, "priority": 2, "message": "  "},
        ):
            with self.subTest(payload=payload):
                self.assertFalse(TicketCreateData(data=payload).is_valid())

    def test_admin_update_is_partial_and_limited_to_known_values(self):
        self.assertTrue(TicketUpdateData(data={}).is_valid())
        self.assertFalse(TicketUpdateData(data={"status": 2}).is_valid())
        self.assertFalse(TicketUpdateData(data={"priority": -1}).is_valid())
        self.assertFalse(TicketUpdateData(data={"message": ""}).is_valid())
        self.assertTrue(
            TicketUpdateData(
                data={"status": 1, "solved": True, "priority": 0, "message": "Feito"}
            ).is_valid()
        )

    def test_empty_admin_update_does_not_touch_the_legacy_timestamp(self):
        ticket = LegacyTicket(
            id=12,
            user=LegacyUser(id=1, email="aluno@example.invalid"),
            datetime=datetime(2026, 1, 2, 3, 4, 5),
            type=0,
            status=0,
            solved=False,
            priority=2,
            message="Ajuda",
        )
        self.assertIs(TicketUpdateData().update(ticket, {}), ticket)

    def test_ticket_serializes_legacy_names_and_owner(self):
        ticket = LegacyTicket(
            id=11,
            user=LegacyUser(id=1, email="aluno@example.invalid"),
            datetime=datetime(2026, 1, 2, 3, 4, 5),
            type=2,
            status=0,
            solved=False,
            priority=2,
            message="Não consigo enviar.",
        )
        data = TicketData(ticket).data
        self.assertEqual(data["users_email"], "aluno@example.invalid")
        self.assertEqual(data["type_name"], "Sugestão")
        self.assertEqual(data["status_name"], "Aberto")
        self.assertEqual(data["priority_name"], "Normal")
        self.assertFalse(data["solved"])


class AlertContractTests(SimpleTestCase):
    def test_alert_requires_the_legacy_columns(self):
        base = {
            "type": 0,
            "recipients": 0,
            "title": "Manutenção",
            "message": "O envio ficará indisponível.",
            "valid": "2026-12-31",
        }
        valid = AlertData(data=base)
        self.assertTrue(valid.is_valid(), valid.errors)
        for payload in (
            {**base, "type": 4},
            {**base, "recipients": 3},
            {**base, "title": ""},
            {**base, "title": "t" * 101},
            {**base, "message": ""},
            {**base, "message": "m" * 256},
            {**base, "valid": "31/12/2026"},
        ):
            with self.subTest(payload=payload):
                self.assertFalse(AlertData(data=payload).is_valid())

    def test_alert_serializes_offering_and_author(self):
        alert = LegacyAlert(
            id=3,
            type=2,
            offering_id=None,
            recipients=0,
            user=LegacyUser(id=2, email="admin@example.invalid"),
            valid=date(2026, 12, 31),
            title="Manutenção",
            message="O envio ficará indisponível.",
        )
        data = AlertData(alert).data
        self.assertEqual(data["user_email"], "admin@example.invalid")
        self.assertIsNone(data["offering_id"])
        self.assertEqual(data["valid"], "2026-12-31")


class SupportPermissionTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    def permissions(self, view, method):
        request = getattr(self.factory, method)("/api/v1/support")
        instance = view()
        instance.request = request
        return instance.get_permissions()

    def test_faq_reads_are_public_and_writes_require_administrator(self):
        self.assertEqual(self.permissions(QuestionListCreate, "get"), ())
        self.assertEqual(self.permissions(QuestionDetail, "get"), ())
        for view in (QuestionListCreate, QuestionDetail):
            with self.subTest(view=view.__name__):
                names = [type(p).__name__ for p in self.permissions(view, "post")]
                self.assertEqual(names, ["IsAuthenticated", "IsInstitutionAdmin"])

    def test_ticket_reads_require_session(self):
        for view in (TicketListCreate, TicketDetail):
            with self.subTest(view=view.__name__):
                names = [type(p).__name__ for p in view().get_permissions()]
                self.assertEqual(names, ["IsAuthenticated"])

    def test_alert_reads_require_session_and_writes_require_administrator(self):
        self.assertEqual(
            [type(p).__name__ for p in self.permissions(AlertListCreate, "get")],
            ["IsAuthenticated"],
        )
        self.assertEqual(
            [type(p).__name__ for p in self.permissions(AlertListCreate, "post")],
            ["IsAuthenticated", "IsInstitutionAdmin"],
        )
        self.assertEqual(
            [type(p).__name__ for p in self.permissions(AlertDetail, "get")],
            ["IsAuthenticated"],
        )


class SupportRouteTests(SimpleTestCase):
    def test_support_routes_are_registered(self):
        for path in (
            "/api/v1/faq",
            "/api/v1/faq/1",
            "/api/v1/tickets",
            "/api/v1/tickets/1",
            "/api/v1/tickets/1/close",
            "/api/v1/tickets/1/solve",
            "/api/v1/alerts",
            "/api/v1/alerts/1",
        ):
            with self.subTest(path=path):
                self.assertIsNotNone(resolve(path).func)
