"""Gestão de tokens pessoais, login da CLI com PKCE e progresso por turma."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlparse

from django.db import transaction
from django.db.models import Count, Max, Q
from django.db.models.functions import Now
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .academic import AcademicView
from .models import (
    ApiToken,
    CliAuthCode,
    LegacyEnrollment,
    LegacyExercise,
    LegacyOffering,
    LegacySubmission,
)
from .token_auth import (
    DEFAULT_TOKEN_SCOPES,
    VALID_TOKEN_SCOPES,
    generate_api_token,
    hash_secret,
)

CLI_CODE_TTL_SECONDS = 120
DEFAULT_TOKEN_TTL_DAYS = 90
MAX_TOKEN_TTL_DAYS = 365


def is_loopback_redirect(uri: str) -> bool:
    """Allow only loopback HTTP callbacks for local CLI PKCE flows."""
    try:
        parsed = urlparse(uri)
    except ValueError:
        return False
    if parsed.scheme != "http":
        return False
    if parsed.hostname not in ("127.0.0.1", "localhost"):
        return False
    return parsed.port is not None and 1024 <= parsed.port <= 65535


def verify_pkce_s256(code_verifier: str, code_challenge: str) -> bool:
    if not (43 <= len(code_verifier) <= 128):
        return False
    digest = hashlib.sha256(code_verifier.encode("ascii", errors="strict")).digest()
    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(computed, code_challenge)


def _normalize_scopes(scopes: list[str] | None) -> list[str]:
    values = list(scopes) if scopes else list(DEFAULT_TOKEN_SCOPES)
    cleaned: list[str] = []
    for scope in values:
        if scope not in VALID_TOKEN_SCOPES:
            raise ValidationError(
                {
                    "scopes": f"Escopo inválido: '{scope}'. Use: {', '.join(VALID_TOKEN_SCOPES)}."
                }
            )
        if scope not in cleaned:
            cleaned.append(scope)
    if not cleaned:
        raise ValidationError({"scopes": "Informe ao menos um escopo."})
    return cleaned


class ApiTokenData(serializers.ModelSerializer):
    active = serializers.SerializerMethodField()

    class Meta:
        model = ApiToken
        fields = (
            "id",
            "name",
            "prefix",
            "scopes",
            "created_at",
            "last_used_at",
            "expires_at",
            "revoked_at",
            "active",
        )

    def get_active(self, token: ApiToken) -> bool:
        if token.revoked_at is not None:
            return False
        return token.expires_at is None or token.expires_at > timezone.now()


class ApiTokenCreateInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    scopes = serializers.ListField(
        child=serializers.CharField(max_length=32), required=False
    )
    expires_in_days = serializers.IntegerField(
        min_value=1, max_value=MAX_TOKEN_TTL_DAYS, default=DEFAULT_TOKEN_TTL_DAYS
    )


class ApiTokenCreateData(ApiTokenData):
    token = serializers.CharField()

    class Meta(ApiTokenData.Meta):
        fields = (*ApiTokenData.Meta.fields, "token")


class ApiTokenListCreate(AcademicView):
    """Lista e cria tokens pessoais revogáveis para o usuário autenticado."""

    @extend_schema(responses=ApiTokenData(many=True))
    def get(self, request):
        account = self.account(request)
        tokens = ApiToken.objects.filter(user_email=account.email).order_by(
            "-created_at"
        )
        return Response(ApiTokenData(tokens, many=True).data)

    @extend_schema(request=ApiTokenCreateInput, responses={201: ApiTokenCreateData})
    def post(self, request):
        account = self.account(request)
        form = ApiTokenCreateInput(data=request.data)
        form.is_valid(raise_exception=True)
        scopes = _normalize_scopes(form.validated_data.get("scopes"))
        raw, prefix, digest = generate_api_token()
        expires_at = timezone.now() + timedelta(
            days=form.validated_data["expires_in_days"]
        )
        token = ApiToken.objects.create(
            user_email=account.email,
            name=form.validated_data["name"].strip(),
            prefix=prefix,
            token_hash=digest,
            scopes=scopes,
            expires_at=expires_at,
        )
        return Response(
            {**ApiTokenData(token).data, "token": raw},
            status=status.HTTP_201_CREATED,
        )


class ApiTokenDetail(AcademicView):
    """Revoga um token pessoal do próprio usuário."""

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        account = self.account(request)
        token = get_object_or_404(ApiToken, pk=pk, user_email=account.email)
        if token.revoked_at is None:
            token.revoked_at = timezone.now()
            token.save(update_fields=("revoked_at",))
        return Response(status=status.HTTP_204_NO_CONTENT)


class CliAuthorizeInput(serializers.Serializer):
    code_challenge = serializers.CharField(min_length=43, max_length=128)
    code_challenge_method = serializers.ChoiceField(choices=("S256",), default="S256")
    redirect_uri = serializers.CharField(max_length=255)
    label = serializers.CharField(max_length=120, default="CLI")
    scopes = serializers.ListField(
        child=serializers.CharField(max_length=32), required=False
    )


class CliAuthorizeData(serializers.Serializer):
    code = serializers.CharField()
    expires_in = serializers.IntegerField()
    redirect_uri = serializers.CharField()
    scopes = serializers.ListField(child=serializers.CharField())


class CliAuthorizeView(AcademicView):
    """Gera código de uso único (PKCE S256) após consentimento do usuário na web."""

    @extend_schema(request=CliAuthorizeInput, responses={201: CliAuthorizeData})
    def post(self, request):
        account = self.account(request)
        form = CliAuthorizeInput(data=request.data)
        form.is_valid(raise_exception=True)
        redirect_uri = form.validated_data["redirect_uri"].strip()
        if not is_loopback_redirect(redirect_uri):
            raise ValidationError(
                {
                    "redirect_uri": "Use um endereço local de retorno (http://127.0.0.1:<porta>/...)."
                }
            )
        scopes = _normalize_scopes(form.validated_data.get("scopes"))
        raw_code = secrets.token_urlsafe(32)
        CliAuthCode.objects.create(
            code_hash=hash_secret(raw_code),
            user_email=account.email,
            label=form.validated_data["label"].strip() or "CLI",
            scopes=scopes,
            code_challenge=form.validated_data["code_challenge"].strip(),
            redirect_uri=redirect_uri,
            expires_at=timezone.now() + timedelta(seconds=CLI_CODE_TTL_SECONDS),
        )
        return Response(
            {
                "code": raw_code,
                "expires_in": CLI_CODE_TTL_SECONDS,
                "redirect_uri": redirect_uri,
                "scopes": scopes,
            },
            status=status.HTTP_201_CREATED,
        )


class CliTokenExchangeInput(serializers.Serializer):
    code = serializers.CharField(min_length=16, max_length=256)
    code_verifier = serializers.CharField(min_length=43, max_length=128)
    redirect_uri = serializers.CharField(max_length=255)


class CliTokenExchangeData(serializers.Serializer):
    token = serializers.CharField()
    token_id = serializers.IntegerField()
    prefix = serializers.CharField()
    email = serializers.EmailField()
    scopes = serializers.ListField(child=serializers.CharField())
    expires_at = serializers.DateTimeField()


class CliTokenExchangeView(APIView):
    """Troca o código PKCE de uso único por um token pessoal revogável."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(request=CliTokenExchangeInput, responses=CliTokenExchangeData)
    def post(self, request):
        form = CliTokenExchangeInput(data=request.data)
        form.is_valid(raise_exception=True)
        raw_code = form.validated_data["code"].strip()
        verifier = form.validated_data["code_verifier"].strip()
        redirect_uri = form.validated_data["redirect_uri"].strip()
        now = timezone.now()

        with transaction.atomic():
            record = (
                CliAuthCode.objects.select_for_update()
                .filter(code_hash=hash_secret(raw_code))
                .first()
            )
            if (
                record is None
                or record.used_at is not None
                or record.expires_at <= now
                or record.redirect_uri != redirect_uri
                or not verify_pkce_s256(verifier, record.code_challenge)
            ):
                raise ValidationError(
                    {
                        "detail": "Código de autorização inválido, expirado ou já utilizado."
                    }
                )
            record.used_at = now
            record.save(update_fields=("used_at",))

            raw_token, prefix, digest = generate_api_token()
            expires_at = now + timedelta(days=DEFAULT_TOKEN_TTL_DAYS)
            token = ApiToken.objects.create(
                user_email=record.user_email,
                name=record.label,
                prefix=prefix,
                token_hash=digest,
                scopes=record.scopes,
                expires_at=expires_at,
            )

        return Response(
            {
                "token": raw_token,
                "token_id": token.pk,
                "prefix": prefix,
                "email": record.user_email,
                "scopes": token.scopes,
                "expires_at": expires_at,
            }
        )


class ExerciseProgressItemData(serializers.Serializer):
    exercise_id = serializers.IntegerField()
    title = serializers.CharField()
    deadline = serializers.DateTimeField()
    attempts = serializers.IntegerField()
    best_score = serializers.FloatField(allow_null=True)
    status = serializers.CharField()


class OfferingProgressData(serializers.Serializer):
    offering_id = serializers.IntegerField()
    scope = serializers.ChoiceField(choices=("self", "class"))
    student_count = serializers.IntegerField()
    exercise_count = serializers.IntegerField()
    exercises = ExerciseProgressItemData(many=True)


class OfferingProgressView(AcademicView):
    """Resumo de progresso na turma: aluno vê o próprio; equipe vê o consolidado."""

    @extend_schema(responses=OfferingProgressData)
    def get(self, request, pk):
        access = self.access(request, pk)
        if not access.can_read_offering():
            raise Http404
        get_object_or_404(LegacyOffering, pk=pk)

        exercises_qs = LegacyExercise.objects.filter(offering_id=pk, removed=False)
        if not access.can_manage_offering():
            exercises_qs = exercises_qs.filter(
                Q(open_date__lt=Now()) | Q(show_before_opening=True)
            )
        exercises = list(
            exercises_qs.only("id", "title", "deadline").order_by("deadline", "id")
        )
        exercise_ids = [ex.id for ex in exercises]

        if access.can_manage_offering():
            students = list(
                LegacyEnrollment.objects.filter(
                    offering_id=pk, role=0, banned=False
                ).values_list("user_email_id", flat=True)
            )
            stats = {}
            if exercise_ids and students:
                for row in (
                    LegacySubmission.objects.filter(
                        exercise_id__in=exercise_ids,
                        user_email_id__in=students,
                    )
                    .values("exercise_id")
                    .annotate(
                        attempts=Count("id"),
                        best_score=Max("score"),
                        students_submitted=Count("user_email_id", distinct=True),
                    )
                ):
                    stats[row["exercise_id"]] = row
            items = []
            for ex in exercises:
                row = stats.get(ex.id)
                submitted = int(row["students_submitted"]) if row else 0
                items.append(
                    {
                        "exercise_id": ex.id,
                        "title": ex.title,
                        "deadline": ex.deadline,
                        "attempts": int(row["attempts"]) if row else 0,
                        "best_score": float(row["best_score"])
                        if row and row["best_score"] is not None
                        else None,
                        "status": f"{submitted}/{len(students)} alunos enviaram",
                    }
                )
            return Response(
                {
                    "offering_id": pk,
                    "scope": "class",
                    "student_count": len(students),
                    "exercise_count": len(exercises),
                    "exercises": items,
                }
            )

        # Student self-progress view.
        stats = {}
        if exercise_ids:
            for row in (
                LegacySubmission.objects.filter(
                    exercise_id__in=exercise_ids,
                    user_email_id=access.email,
                )
                .values("exercise_id")
                .annotate(attempts=Count("id"), best_score=Max("score"))
            ):
                stats[row["exercise_id"]] = row
        items = []
        for ex in exercises:
            row = stats.get(ex.id)
            attempts = int(row["attempts"]) if row else 0
            best = (
                float(row["best_score"])
                if row and row["best_score"] is not None
                else None
            )
            if attempts == 0:
                state = "sem-envio"
            elif best is None:
                state = "aguardando"
            elif best >= 5.0:
                state = "concluido"
            else:
                state = "sem-acerto"
            items.append(
                {
                    "exercise_id": ex.id,
                    "title": ex.title,
                    "deadline": ex.deadline,
                    "attempts": attempts,
                    "best_score": best,
                    "status": state,
                }
            )
        return Response(
            {
                "offering_id": pk,
                "scope": "self",
                "student_count": 1,
                "exercise_count": len(exercises),
                "exercises": items,
            }
        )
