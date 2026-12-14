"""Autenticação por Bearer token pessoal revogável com verificação de escopos."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied

from .models import ApiToken, LegacyUser

VALID_TOKEN_SCOPES = ("read", "drafts:write", "validate", "publish")
DEFAULT_TOKEN_SCOPES = ("read", "drafts:write", "validate")
TOKEN_PREFIX = "rc_"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def generate_api_token() -> tuple[str, str, str]:
    """Return ``(raw_token, prefix, sha256_hex)``."""
    raw = f"{TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    return raw, raw[:12], hash_secret(raw)


class TokenPrincipal:
    """Usuário autenticado via token pessoal; compatível com ``request.user``."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, email: str, token: ApiToken):
        self.username = email
        self.email = email
        self.api_token = token

    def get_username(self) -> str:
        return self.username


def required_scope_for_request(method: str, path: str) -> str:
    verb = method.upper()
    if verb in SAFE_METHODS:
        return "read"
    normalized = path.rstrip("/")
    if normalized.endswith(("/publish", "/approve")):
        return "publish"
    if "/reference-runs" in normalized or "/reference-preflight" in normalized:
        return "validate"
    return "drafts:write"


def check_token_scope(token: ApiToken, method: str, path: str) -> None:
    scopes = set(token.scopes or ())
    needed = required_scope_for_request(method, path)
    if needed == "read":
        if not scopes.intersection({"read", "drafts:write", "validate", "publish"}):
            raise PermissionDenied("O token não possui escopo de leitura.")
        return
    if needed not in scopes:
        raise PermissionDenied(
            f"O token pessoal não possui o escopo '{needed}' exigido por esta operação."
        )


class BearerTokenAuthentication(BaseAuthentication):
    """Authenticates ``Authorization: Bearer rc_...`` tokens without CSRF."""

    keyword = "Bearer"

    def authenticate(self, request):
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header:
            return None
        parts = header.split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return None
        raw = parts[1].strip()
        if not raw:
            raise AuthenticationFailed("Token Bearer vazio.")
        now = timezone.now()
        token = (
            ApiToken.objects.filter(
                token_hash=hash_secret(raw),
                revoked_at__isnull=True,
            )
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
            .first()
        )
        if token is None:
            raise AuthenticationFailed("Token inválido, expirado ou revogado.")
        if not LegacyUser.objects.filter(
            email=token.user_email, confirmed=True
        ).exists():
            raise AuthenticationFailed("Conta associada ao token não está ativa.")
        check_token_scope(token, request.method, request.path)
        if token.last_used_at is None or (now - token.last_used_at) > timedelta(
            seconds=60
        ):
            token.last_used_at = now
            token.save(update_fields=("last_used_at",))
        return TokenPrincipal(token.user_email, token), token

    def authenticate_header(self, request):
        return self.keyword


class BearerTokenScheme(OpenApiAuthenticationExtension):
    target_class = "apps.core.token_auth.BearerTokenAuthentication"
    name = "bearerTokenAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "rc_token",
        }
