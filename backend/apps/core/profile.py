"""Identidade autenticada: perfil acadêmico e troca de senha.

O cadastro acadêmico vive em ``users`` (mapeado por :class:`LegacyUser`) e a
senha de login vive no usuário Django. Os dois são ligados pelo e-mail, que é o
``username`` da conta e a chave primária do cadastro legado. Este módulo altera
somente o nome, o identificador e a senha do Django; a coluna ``users.password``
guarda o hash md5 do PHP e não é escrita aqui.

O login Google e o envio de e-mail não são chamados por estes endpoints. A flag
``google_enabled`` apenas reflete a configuração do processo; quando o fluxo
externo for validado no piloto, nada muda neste contrato.
"""

import contextlib
import smtplib

from django.conf import settings
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .identity import google_enabled
from .models import (
    ActionPlan,
    ExerciseList,
    LegacyLog,
    LegacyUniversity,
    LegacyUser,
    OfferingMail,
    ReferenceRun,
    SubmissionComment,
    TeachingJob,
)
from .smtp_config import get_effective_smtp_config, open_runtime_smtp_connection
from .teaching_mail import smtp_configured


class UniversitySummary(serializers.Serializer):
    id = serializers.IntegerField()
    abbreviation = serializers.CharField()
    name = serializers.CharField()
    student_identifier_text = serializers.CharField(allow_blank=True, allow_null=True)


class ProfileData(serializers.Serializer):
    name = serializers.CharField()
    email = serializers.EmailField()
    identifier = serializers.CharField(allow_blank=True)
    identifier_label = serializers.CharField()
    university = UniversitySummary(allow_null=True)
    google_enabled = serializers.BooleanField()


class ProfileUpdate(serializers.Serializer):
    """Somente nome e identificador são editáveis pelo próprio usuário.

    O e-mail é a chave do cadastro e a instituição é definida pela administração
    acadêmica; ambos aparecem no GET e são ignorados se enviados no PATCH.
    """

    name = serializers.CharField(max_length=255, required=False)
    identifier = serializers.CharField(max_length=50, required=False, allow_blank=True)

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Informe o nome.")
        return value

    def validate_identifier(self, value: str) -> str:
        return value.strip()


class PasswordChangeData(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False, write_only=True)
    new_password = serializers.CharField(trim_whitespace=False, write_only=True)


class PasswordChanged(serializers.Serializer):
    detail = serializers.CharField()


def profile_payload(account: LegacyUser) -> dict:
    university = (
        LegacyUniversity.objects.filter(pk=account.university_id).first()
        if account.university_id is not None
        else None
    )
    identifier_label = "Matrícula"
    if university is not None and university.student_identifier_text:
        identifier_label = university.student_identifier_text
    return {
        "name": account.name,
        "email": account.email,
        "identifier": account.identifier or "",
        "identifier_label": identifier_label,
        "university": UniversitySummary(university).data if university else None,
        "google_enabled": google_enabled(),
    }


def legacy_account(request) -> LegacyUser:
    """O vínculo é revalidado a cada chamada; conta desconfirmada não opera."""
    return get_object_or_404(
        LegacyUser, email=request.user.get_username(), confirmed=True
    )


class SessionProfileView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=ProfileData)
    def get(self, request):
        return Response(profile_payload(legacy_account(request)))

    @extend_schema(request=ProfileUpdate, responses=ProfileData)
    def patch(self, request):
        update = ProfileUpdate(data=request.data)
        update.is_valid(raise_exception=True)
        with transaction.atomic():
            account = get_object_or_404(
                LegacyUser.objects.select_for_update(),
                email=request.user.get_username(),
                confirmed=True,
            )
            fields = list(update.validated_data)
            for field in fields:
                setattr(account, field, update.validated_data[field])
            if fields:
                account.save(update_fields=fields)
        return Response(profile_payload(account))


class SessionPasswordView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=PasswordChangeData, responses={200: PasswordChanged})
    def post(self, request):
        data = PasswordChangeData(data=request.data)
        data.is_valid(raise_exception=True)
        current = data.validated_data["current_password"]
        new = data.validated_data["new_password"]

        # Revalida o vínculo antes de mexer na credencial: um usuário Django sem
        # cadastro confirmado não troca senha por esta rota.
        legacy_account(request)
        if not request.user.check_password(current):
            raise serializers.ValidationError(
                {"current_password": ["Senha atual incorreta."]}
            )
        if current == new:
            raise serializers.ValidationError(
                {"new_password": ["A nova senha deve ser diferente da senha atual."]}
            )
        try:
            validate_password(new, request.user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {"new_password": list(error.messages)}
            ) from error

        request.user.set_password(new)
        request.user.save(update_fields=["password"])
        # Mantém a sessão que trocou a senha; as demais sessões caem porque o
        # hash de sessão muda junto com a senha (semântica do Django).
        update_session_auth_hash(request._request, request.user)
        return Response({"detail": "Senha alterada."})


class EmailChangeData(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False, write_only=True)
    new_email = serializers.EmailField(max_length=255)

    def validate_new_email(self, value: str) -> str:
        return value.strip().lower()


def _sync_audit_emails(old_email: str, new_email: str) -> None:
    """Atualiza colunas textuais de auditoria quando o usuário altera o e-mail."""
    SubmissionComment.objects.filter(author_email=old_email).update(
        author_email=new_email
    )
    TeachingJob.objects.filter(requested_by=old_email).update(requested_by=new_email)
    ReferenceRun.objects.filter(requested_by=old_email).update(requested_by=new_email)
    ExerciseList.objects.filter(created_by=old_email).update(created_by=new_email)
    OfferingMail.objects.filter(requested_by=old_email).update(requested_by=new_email)
    ActionPlan.objects.filter(created_by=old_email).update(created_by=new_email)
    ActionPlan.objects.filter(approved_by=old_email).update(approved_by=new_email)
    LegacyLog.objects.filter(user_email=old_email).update(user_email=new_email)


class SessionEmailView(APIView):
    """Altera o e-mail da conta mantendo ``users.id``, histórico e sessão ativa."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(request=EmailChangeData, responses=ProfileData)
    def post(self, request):
        data = EmailChangeData(data=request.data)
        data.is_valid(raise_exception=True)
        current_password = data.validated_data["current_password"]
        new_email = data.validated_data["new_email"]

        account = legacy_account(request)
        if not request.user.check_password(current_password):
            raise serializers.ValidationError(
                {"current_password": ["Senha atual incorreta."]}
            )
        old_email = account.email
        if new_email == old_email.lower():
            raise serializers.ValidationError(
                {"new_email": ["Informe um e-mail diferente do atual."]}
            )

        user_model = get_user_model()
        with transaction.atomic():
            locked = get_object_or_404(
                LegacyUser.objects.select_for_update(),
                pk=account.id,
                confirmed=True,
            )
            if (
                LegacyUser.objects.filter(email__iexact=new_email)
                .exclude(pk=locked.id)
                .exists()
                or user_model.objects.filter(username__iexact=new_email)
                .exclude(pk=request.user.pk)
                .exists()
            ):
                raise serializers.ValidationError(
                    {"new_email": ["Este e-mail já está em uso por outra conta."]}
                )
            locked.email = new_email
            locked.save(update_fields=["email"])
            request.user.username = new_email
            request.user.email = new_email
            request.user.save(update_fields=["username", "email"])
            _sync_audit_emails(old_email, new_email)

        if smtp_configured():
            effective = get_effective_smtp_config()
            with contextlib.suppress(OSError, smtplib.SMTPException):
                send_mail(
                    subject="[mecha.run.codes] E-mail da conta alterado",
                    message=(
                        f"O e-mail da sua conta no mecha.run.codes foi alterado de "
                        f"{old_email} para {new_email}."
                    ),
                    from_email=effective.from_email or settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[new_email],
                    fail_silently=False,
                    connection=open_runtime_smtp_connection(
                        effective, fail_silently=False
                    ),
                )

        return Response(profile_payload(locked))
