"""Configuração dinâmica de SMTP via painel de administração com fallback para ambiente."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import smtplib
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.mail import get_connection, send_mail
from django.core.mail.backends.smtp import EmailBackend as DjangoSmtpEmailBackend
from django.db import OperationalError, ProgrammingError, transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .access import IsInstitutionAdmin
from .models import SmtpSettings

SMTP_SINGLETON_ID = 1


def _fernet() -> Fernet:
    digest = hashlib.sha256(
        f"runcodes-smtp-secret:{settings.SECRET_KEY}".encode()
    ).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_smtp_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_smtp_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError):
        return ""


@dataclass(frozen=True)
class EffectiveSmtpConfig:
    source: Literal["database", "env", "none"]
    configured: bool
    host: str
    port: int
    username: str
    password: str
    has_password: bool
    use_tls: bool
    use_ssl: bool
    from_email: str
    timeout: int
    updated_at: datetime | None = None
    updated_by: str = ""


def _load_db_settings() -> SmtpSettings | None:
    try:
        return SmtpSettings.objects.filter(pk=SMTP_SINGLETON_ID, enabled=True).first()
    except (OperationalError, ProgrammingError):
        return None


def get_effective_smtp_config() -> EffectiveSmtpConfig:
    record = _load_db_settings()
    if record is not None and record.host.strip():
        password = decrypt_smtp_secret(record.password_encrypted)
        return EffectiveSmtpConfig(
            source="database",
            configured=True,
            host=record.host.strip(),
            port=int(record.port or 587),
            username=record.username.strip(),
            password=password,
            has_password=bool(password),
            use_tls=bool(record.use_tls),
            use_ssl=bool(record.use_ssl),
            from_email=(record.from_email or settings.DEFAULT_FROM_EMAIL).strip(),
            timeout=int(record.timeout or 15),
            updated_at=record.updated_at,
            updated_by=record.updated_by or "",
        )

    env_host = str(getattr(settings, "EMAIL_HOST", "") or "").strip()
    env_backend = str(getattr(settings, "EMAIL_BACKEND", "") or "")
    env_configured = (
        env_backend == "django.core.mail.backends.smtp.EmailBackend" and bool(env_host)
    )
    env_password = str(getattr(settings, "EMAIL_HOST_PASSWORD", "") or "")
    return EffectiveSmtpConfig(
        source="env" if env_configured else "none",
        configured=env_configured,
        host=env_host,
        port=int(getattr(settings, "EMAIL_PORT", 587) or 587),
        username=str(getattr(settings, "EMAIL_HOST_USER", "") or "").strip(),
        password=env_password,
        has_password=bool(env_password),
        use_tls=bool(getattr(settings, "EMAIL_USE_TLS", True)),
        use_ssl=bool(getattr(settings, "EMAIL_USE_SSL", False)),
        from_email=str(
            getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@mecha.run.codes")
        ).strip(),
        timeout=int(getattr(settings, "RUNCODES_SMTP_TIMEOUT", 15) or 15),
    )


def open_runtime_smtp_connection(
    cfg: EffectiveSmtpConfig | None = None,
    *,
    fail_silently: bool = False,
):
    effective = cfg or get_effective_smtp_config()
    if effective.source == "database" and effective.configured:
        return DjangoSmtpEmailBackend(
            host=effective.host,
            port=effective.port,
            username=effective.username,
            password=effective.password,
            use_tls=effective.use_tls,
            use_ssl=effective.use_ssl,
            timeout=effective.timeout,
            fail_silently=fail_silently,
        )
    return get_connection(fail_silently=fail_silently)


def send_runtime_mail(
    subject: str,
    message: str,
    recipient_list: list[str],
    *,
    from_email: str | None = None,
    fail_silently: bool = False,
) -> int:
    effective = get_effective_smtp_config()
    sender = (from_email or effective.from_email or settings.DEFAULT_FROM_EMAIL).strip()
    connection = open_runtime_smtp_connection(effective, fail_silently=fail_silently)
    return send_mail(
        subject=subject,
        message=message,
        from_email=sender,
        recipient_list=recipient_list,
        fail_silently=fail_silently,
        connection=connection,
    )


class SmtpConfigResponse(serializers.Serializer):
    source = serializers.ChoiceField(choices=("database", "env", "none"))
    configured = serializers.BooleanField()
    host = serializers.CharField(allow_blank=True)
    port = serializers.IntegerField()
    username = serializers.CharField(allow_blank=True)
    has_password = serializers.BooleanField()
    use_tls = serializers.BooleanField()
    use_ssl = serializers.BooleanField()
    from_email = serializers.CharField(allow_blank=True)
    timeout = serializers.IntegerField()
    updated_at = serializers.DateTimeField(allow_null=True)
    updated_by = serializers.CharField(allow_blank=True)


class SmtpConfigInput(serializers.Serializer):
    host = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)
    port = serializers.IntegerField(min_value=1, max_value=65535, default=587)
    username = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    password = serializers.CharField(
        max_length=512, required=False, allow_blank=True, write_only=True
    )
    clear_password = serializers.BooleanField(required=False, default=False)
    use_tls = serializers.BooleanField(required=False, default=True)
    use_ssl = serializers.BooleanField(required=False, default=False)
    from_email = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    timeout = serializers.IntegerField(min_value=1, max_value=120, default=15)

    def validate(self, attrs):
        if attrs.get("use_tls") and attrs.get("use_ssl"):
            raise serializers.ValidationError(
                {
                    "use_ssl": [
                        "Ative STARTTLS ou SSL/TLS, nunca os dois ao mesmo tempo."
                    ]
                }
            )
        return attrs


class SmtpTestInput(serializers.Serializer):
    check_only = serializers.BooleanField(required=False, default=False)
    recipient = serializers.EmailField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if not attrs.get("check_only") and not attrs.get("recipient"):
            raise serializers.ValidationError(
                {
                    "recipient": [
                        "Informe um e-mail de destino ou marque apenas testar conexão."
                    ]
                }
            )
        return attrs


class SmtpTestResponse(serializers.Serializer):
    ok = serializers.BooleanField()
    mode = serializers.ChoiceField(choices=("check_only", "send"))
    source = serializers.ChoiceField(choices=("database", "env", "none"))
    host = serializers.CharField(allow_blank=True)
    port = serializers.IntegerField()
    detail = serializers.CharField()


def _serialize_config(cfg: EffectiveSmtpConfig) -> dict:
    return {
        "source": cfg.source,
        "configured": cfg.configured,
        "host": cfg.host,
        "port": cfg.port,
        "username": cfg.username,
        "has_password": cfg.has_password,
        "use_tls": cfg.use_tls,
        "use_ssl": cfg.use_ssl,
        "from_email": cfg.from_email,
        "timeout": cfg.timeout,
        "updated_at": cfg.updated_at,
        "updated_by": cfg.updated_by,
    }


class AdminSmtpConfigView(APIView):
    """Consulta, salva ou remove a configuração de SMTP gerenciada pela administração."""

    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(responses=SmtpConfigResponse)
    def get(self, request):
        return Response(_serialize_config(get_effective_smtp_config()))

    @extend_schema(request=SmtpConfigInput, responses=SmtpConfigResponse)
    def put(self, request):
        form = SmtpConfigInput(data=request.data)
        form.is_valid(raise_exception=True)
        values = form.validated_data

        with transaction.atomic():
            current = SmtpSettings.objects.select_for_update().filter(
                pk=SMTP_SINGLETON_ID
            ).first()
            if values.get("clear_password"):
                encrypted_password = ""
            elif values.get("password"):
                encrypted_password = encrypt_smtp_secret(values["password"])
            elif current is not None:
                encrypted_password = current.password_encrypted
            else:
                encrypted_password = ""

            SmtpSettings.objects.update_or_create(
                pk=SMTP_SINGLETON_ID,
                defaults={
                    "enabled": True,
                    "host": values["host"].strip(),
                    "port": values["port"],
                    "username": values.get("username", "").strip(),
                    "password_encrypted": encrypted_password,
                    "use_tls": values["use_tls"],
                    "use_ssl": values["use_ssl"],
                    "from_email": values.get("from_email", "").strip(),
                    "timeout": values["timeout"],
                    "updated_by": request.user.get_username(),
                },
            )
        return Response(_serialize_config(get_effective_smtp_config()))

    @extend_schema(responses=SmtpConfigResponse)
    def delete(self, request):
        """Remove o override salvo no banco e volta a usar as variáveis de ambiente."""
        SmtpSettings.objects.filter(pk=SMTP_SINGLETON_ID).delete()
        return Response(_serialize_config(get_effective_smtp_config()))


class AdminSmtpTestView(APIView):
    """Testa a conexão SMTP efetiva ou envia um e-mail real de verificação."""

    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(request=SmtpTestInput, responses=SmtpTestResponse)
    def post(self, request):
        form = SmtpTestInput(data=request.data)
        form.is_valid(raise_exception=True)
        check_only = bool(form.validated_data["check_only"])
        recipient = form.validated_data.get("recipient", "").strip()

        cfg = get_effective_smtp_config()
        if not cfg.configured:
            return Response(
                {
                    "ok": False,
                    "mode": "check_only" if check_only else "send",
                    "source": cfg.source,
                    "host": cfg.host,
                    "port": cfg.port,
                    "detail": (
                        "SMTP não configurado. Informe host e credenciais acima "
                        "ou defina RUNCODES_SMTP_HOST no ambiente."
                    ),
                },
                status=400,
            )

        try:
            if check_only:
                conn = open_runtime_smtp_connection(cfg, fail_silently=False)
                try:
                    conn.open()
                finally:
                    with contextlib.suppress(OSError, smtplib.SMTPException):
                        conn.close()
                return Response(
                    {
                        "ok": True,
                        "mode": "check_only",
                        "source": cfg.source,
                        "host": cfg.host,
                        "port": cfg.port,
                        "detail": (
                            f"Conexão e autenticação SMTP confirmadas em "
                            f"{cfg.host}:{cfg.port}."
                        ),
                    }
                )

            sent = send_runtime_mail(
                subject="[mecha.run.codes] Teste de configuração SMTP",
                message=(
                    "Esta é uma mensagem de teste disparada pelo painel de "
                    "administração do mecha.run.codes.\n\n"
                    f"Servidor: {cfg.host}:{cfg.port} (origem: {cfg.source})"
                ),
                recipient_list=[recipient],
                fail_silently=False,
            )
            if not sent:
                return Response(
                    {
                        "ok": False,
                        "mode": "send",
                        "source": cfg.source,
                        "host": cfg.host,
                        "port": cfg.port,
                        "detail": "O servidor SMTP não confirmou o envio da mensagem.",
                    },
                    status=502,
                )
            return Response(
                {
                    "ok": True,
                    "mode": "send",
                    "source": cfg.source,
                    "host": cfg.host,
                    "port": cfg.port,
                    "detail": f"E-mail de teste enviado para {recipient}.",
                }
            )
        except (OSError, smtplib.SMTPException) as error:
            return Response(
                {
                    "ok": False,
                    "mode": "check_only" if check_only else "send",
                    "source": cfg.source,
                    "host": cfg.host,
                    "port": cfg.port,
                    "detail": f"Falha no SMTP ({cfg.host}:{cfg.port}): {error}",
                },
                status=502,
            )
