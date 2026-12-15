"""Diagnóstico seguro da configuração SMTP (handshake e envio opcional de teste)."""

from __future__ import annotations

import contextlib
import smtplib

from django.conf import settings
from django.core.mail import get_connection, send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Valida a configuração SMTP (TCP/TLS/SSL/AUTH) e opcionalmente envia "
        "um e-mail de teste."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--to",
            default="",
            help="E-mail destinatário para enviar uma mensagem real de teste.",
        )
        parser.add_argument(
            "--check-only",
            action="store_true",
            help="Valida apenas a conexão e autenticação SMTP sem enviar e-mail.",
        )

    def handle(self, *args, **options):
        recipient = (options["to"] or "").strip()
        check_only = bool(options["check_only"])
        if not check_only and not recipient:
            raise CommandError("Informe --check-only ou --to <email>.")

        if not getattr(settings, "RUNCODES_SMTP_ENABLED", False):
            raise CommandError(
                "SMTP não configurado: defina RUNCODES_SMTP_HOST antes de testar."
            )

        if settings.EMAIL_USE_TLS and settings.EMAIL_USE_SSL:
            raise CommandError(
                "Configuração inválida: use RUNCODES_SMTP_TLS=1 (porta 587) "
                "OU RUNCODES_SMTP_SSL=1 (porta 465), nunca ambos."
            )

        self.stdout.write(
            f"SMTP host={settings.EMAIL_HOST} port={settings.EMAIL_PORT} "
            f"tls={int(bool(settings.EMAIL_USE_TLS))} "
            f"ssl={int(bool(settings.EMAIL_USE_SSL))} "
            f"user={settings.EMAIL_HOST_USER or '(anon)'} "
            f"password_set={'sim' if settings.EMAIL_HOST_PASSWORD else 'não'} "
            f"from={settings.DEFAULT_FROM_EMAIL} "
            f"timeout={settings.EMAIL_TIMEOUT}s"
        )

        connection = get_connection(fail_silently=False)
        try:
            connection.open()
            if check_only:
                self.stdout.write(
                    self.style.SUCCESS("OK: conexão SMTP validada sem enviar e-mail.")
                )
                return
            sent = send_mail(
                subject="[mecha.run.codes] Teste de configuração SMTP",
                message=(
                    "Esta é uma mensagem automática de teste enviada pelo comando "
                    "manage.py test_smtp do mecha.run.codes."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient],
                fail_silently=False,
                connection=connection,
            )
            if not sent:
                raise CommandError("O backend SMTP não confirmou o envio da mensagem.")
            self.stdout.write(
                self.style.SUCCESS(f"OK: e-mail de teste enviado para {recipient}.")
            )
        except (OSError, smtplib.SMTPException, ValueError) as error:
            raise CommandError(f"Falha ao conectar/enviar via SMTP: {error}") from error
        finally:
            with contextlib.suppress(OSError, smtplib.SMTPException):
                connection.close()
