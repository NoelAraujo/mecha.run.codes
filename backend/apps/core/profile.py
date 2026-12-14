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

from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .identity import google_enabled
from .models import LegacyUniversity, LegacyUser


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
