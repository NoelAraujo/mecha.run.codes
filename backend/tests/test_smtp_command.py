"""Testes da configuração SMTP e do comando de diagnóstico ``test_smtp``."""

from io import StringIO
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings


class TestSmtpCommandTests(SimpleTestCase):
    @override_settings(RUNCODES_SMTP_ENABLED=False, RUNCODES_SMTP_HOST="")
    def test_rejects_when_smtp_host_is_not_configured(self):
        with self.assertRaises(CommandError) as ctx:
            call_command("test_smtp", "--check-only", stdout=StringIO())
        self.assertIn("RUNCODES_SMTP_HOST", str(ctx.exception))

    @override_settings(
        RUNCODES_SMTP_ENABLED=True,
        RUNCODES_SMTP_HOST="smtp.instituicao.edu.br",
        EMAIL_HOST="smtp.instituicao.edu.br",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=True,
        EMAIL_HOST_USER="runcodes@instituicao.edu.br",
        EMAIL_HOST_PASSWORD="secret-value-must-not-leak",
        DEFAULT_FROM_EMAIL="runcodes@instituicao.edu.br",
    )
    def test_rejects_conflicting_tls_and_ssl(self):
        with self.assertRaises(CommandError) as ctx:
            call_command("test_smtp", "--check-only", stdout=StringIO())
        self.assertIn("TLS", str(ctx.exception))
        self.assertNotIn("secret-value-must-not-leak", str(ctx.exception))

    @override_settings(
        RUNCODES_SMTP_ENABLED=True,
        RUNCODES_SMTP_HOST="smtp.instituicao.edu.br",
        EMAIL_HOST="smtp.instituicao.edu.br",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=False,
        EMAIL_HOST_USER="runcodes@instituicao.edu.br",
        EMAIL_HOST_PASSWORD="secret-value-must-not-leak",
        DEFAULT_FROM_EMAIL="runcodes@instituicao.edu.br",
    )
    def test_check_only_opens_and_closes_connection_without_leaking_password(self):
        conn = MagicMock()
        out = StringIO()
        with patch(
            "apps.core.management.commands.test_smtp.get_connection", return_value=conn
        ):
            call_command("test_smtp", "--check-only", stdout=out)
        conn.open.assert_called_once()
        conn.close.assert_called_once()
        output = out.getvalue()
        self.assertIn("smtp.instituicao.edu.br", output)
        self.assertNotIn("secret-value-must-not-leak", output)

    @override_settings(
        RUNCODES_SMTP_ENABLED=True,
        RUNCODES_SMTP_HOST="smtp.instituicao.edu.br",
        EMAIL_HOST="smtp.instituicao.edu.br",
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=False,
        EMAIL_HOST_USER="runcodes@instituicao.edu.br",
        EMAIL_HOST_PASSWORD="secret-value-must-not-leak",
        DEFAULT_FROM_EMAIL="runcodes@instituicao.edu.br",
    )
    def test_sends_test_email_when_to_is_provided(self):
        conn = MagicMock()
        out = StringIO()
        with (
            patch(
                "apps.core.management.commands.test_smtp.get_connection",
                return_value=conn,
            ),
            patch(
                "apps.core.management.commands.test_smtp.send_mail", return_value=1
            ) as mock_send,
        ):
            call_command("test_smtp", "--to", "prof@instituicao.edu.br", stdout=out)
        mock_send.assert_called_once()
        self.assertEqual(
            mock_send.call_args.kwargs["recipient_list"], ["prof@instituicao.edu.br"]
        )
        self.assertIn("prof@instituicao.edu.br", out.getvalue())
