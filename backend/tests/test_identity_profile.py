"""Contrato de identidade: perfil autenticado, troca de senha e reset em JSON.

O cadastro acadêmico vive na tabela legada ``users`` e a senha vive no usuário
Django; os dois são ligados pelo e-mail (``username``). As tabelas legadas são
``managed=False``, então este módulo as cria no banco de teste com o
``schema_editor``, como fazem os scripts ``tests/smoke_*`` no banco real.

Esta suíte precisa de PostgreSQL. O job ``checks`` do CI não sobe banco, por
isso o módulo é ignorado quando o servidor configurado não está acessível; a
execução local com ``RUNCODES_DB_HOST/PORT/USERNAME/PASSWORD`` roda de fato.
"""

from __future__ import annotations

import socket

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.db import connection
from django.test import Client, override_settings
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.core.models import LegacyUniversity, LegacyUser

PASSWORD = "SenhaForte!2026"
NEW_PASSWORD = "OutraSenha!2027"


def _postgres_reachable() -> bool:
    config = settings.DATABASES["default"]
    try:
        with socket.create_connection((config["HOST"], int(config["PORT"])), timeout=1):
            return True
    except OSError:
        return False


pytestmark = [
    pytest.mark.django_db,
    pytest.mark.skipif(
        not _postgres_reachable(),
        reason="PostgreSQL indisponível: a suíte de identidade é de integração.",
    ),
]


@pytest.fixture(scope="module", autouse=True)
def legacy_schema(django_db_setup, django_db_blocker):
    """Cria ``users``/``universities``; as migrações não criam modelos legados."""
    with django_db_blocker.unblock():
        existing = set(connection.introspection.table_names())
        with connection.schema_editor() as editor:
            if LegacyUniversity._meta.db_table not in existing:
                editor.create_model(LegacyUniversity)
            if LegacyUser._meta.db_table not in existing:
                editor.create_model(LegacyUser)


@pytest.fixture
def university() -> LegacyUniversity:
    return LegacyUniversity.objects.create(
        abbreviation="ICMC",
        name="Instituto de Ciências Matemáticas e de Computação",
        student_identifier_text="Número USP",
    )


def make_account(
    university: LegacyUniversity | None = None,
    *,
    email: str = "aluno@example.invalid",
    name: str = "Ana Aluna",
    identifier: str = "12345678",
    confirmed: bool = True,
) -> tuple[object, LegacyUser]:
    """Cria o cadastro legado e o usuário Django com o mesmo e-mail."""
    legacy = LegacyUser.objects.create(
        email=email,
        name=name,
        password="legacy-md5",
        type=0,
        creation=timezone.now(),
        confirmed=confirmed,
        university_id=university.pk if university else None,
        identifier=identifier,
    )
    account = get_user_model().objects.create_user(
        username=email, email=email, password=PASSWORD
    )
    return account, legacy


def sign_in(user, password: str = PASSWORD) -> Client:
    client = Client()
    assert client.login(username=user.get_username(), password=password)
    return client


# ---------------------------------------------------------------- perfil


def test_profile_requires_authentication():
    client = Client()
    for method, path in (
        ("get", "/api/v1/session/profile"),
        ("patch", "/api/v1/session/profile"),
        ("post", "/api/v1/session/password"),
    ):
        response = getattr(client, method)(path)
        assert response.status_code == 403, (method, path, response.status_code)


def test_profile_returns_identity_and_google_flag(university):
    user, _ = make_account(university)
    client = sign_in(user)

    response = client.get("/api/v1/session/profile")

    assert response.status_code == 200
    assert response.json() == {
        "name": "Ana Aluna",
        "email": "aluno@example.invalid",
        "identifier": "12345678",
        "identifier_label": "Número USP",
        "university": {
            "id": university.pk,
            "abbreviation": "ICMC",
            "name": "Instituto de Ciências Matemáticas e de Computação",
            "student_identifier_text": "Número USP",
        },
        "google_enabled": False,
    }


def test_profile_without_institution_uses_default_identifier_label():
    user, _ = make_account()
    client = sign_in(user)

    data = client.get("/api/v1/session/profile").json()

    assert data["university"] is None
    assert data["identifier_label"] == "Matrícula"


@override_settings(
    GOOGLE_CLIENT_ID="client-id",
    GOOGLE_CLIENT_SECRET="client-secret",
    GOOGLE_HOSTED_DOMAIN="example.invalid",
    GOOGLE_REDIRECT_URI="https://example.invalid/api/v1/session/google/callback",
)
def test_google_enabled_follows_configuration():
    user, _ = make_account()
    client = sign_in(user)

    assert client.get("/api/v1/session/profile").json()["google_enabled"] is True


@override_settings(GOOGLE_CLIENT_ID="client-id")
def test_google_enabled_requires_complete_configuration():
    user, _ = make_account()
    client = sign_in(user)

    assert client.get("/api/v1/session/profile").json()["google_enabled"] is False


def test_profile_patch_updates_only_allowed_fields(university):
    user, legacy = make_account(university)
    client = sign_in(user)

    response = client.patch(
        "/api/v1/session/profile",
        {
            "name": "  Ana Souza  ",
            "identifier": " 87654321 ",
            "email": "outro@example.invalid",
            "university_id": None,
        },
        content_type="application/json",
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Ana Souza"
    assert response.json()["identifier"] == "87654321"
    assert response.json()["email"] == "aluno@example.invalid"
    assert response.json()["university"]["id"] == university.pk
    legacy.refresh_from_db()
    assert legacy.name == "Ana Souza"
    assert legacy.identifier == "87654321"
    assert legacy.email == "aluno@example.invalid"
    assert legacy.university_id == university.pk


def test_profile_patch_rejects_invalid_values():
    user, legacy = make_account()
    client = sign_in(user)

    blank = client.patch(
        "/api/v1/session/profile",
        {"name": "   "},
        content_type="application/json",
    )
    long_identifier = client.patch(
        "/api/v1/session/profile",
        {"identifier": "x" * 51},
        content_type="application/json",
    )

    assert blank.status_code == 400
    assert "name" in blank.json()
    assert long_identifier.status_code == 400
    assert "identifier" in long_identifier.json()
    legacy.refresh_from_db()
    assert legacy.name == "Ana Aluna"
    assert legacy.identifier == "12345678"


def test_profile_requires_confirmed_legacy_account():
    user, _ = make_account(confirmed=False)
    client = sign_in(user)

    assert client.get("/api/v1/session/profile").status_code == 404
    assert (
        client.patch(
            "/api/v1/session/profile", {"name": "Ana"}, content_type="application/json"
        ).status_code
        == 404
    )


# ---------------------------------------------------------------- senha


def test_password_change_requires_current_password():
    user, _ = make_account()
    client = sign_in(user)

    response = client.post(
        "/api/v1/session/password",
        {"current_password": "errada", "new_password": NEW_PASSWORD},
        content_type="application/json",
    )

    assert response.status_code == 400
    assert "current_password" in response.json()
    user.refresh_from_db()
    assert user.check_password(PASSWORD)
    assert client.get("/api/v1/session/profile").status_code == 200


def test_password_change_validates_new_password():
    user, _ = make_account()
    client = sign_in(user)

    short = client.post(
        "/api/v1/session/password",
        {"current_password": PASSWORD, "new_password": "curta"},
        content_type="application/json",
    )
    repeated = client.post(
        "/api/v1/session/password",
        {"current_password": PASSWORD, "new_password": PASSWORD},
        content_type="application/json",
    )

    assert short.status_code == 400
    assert "new_password" in short.json()
    assert repeated.status_code == 400
    assert "new_password" in repeated.json()
    user.refresh_from_db()
    assert user.check_password(PASSWORD)


def test_password_change_updates_django_user_and_keeps_session():
    user, legacy = make_account()
    client = sign_in(user)

    response = client.post(
        "/api/v1/session/password",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        content_type="application/json",
    )

    assert response.status_code == 200
    assert response.json() == {"detail": "Senha alterada."}
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    # A sessão que trocou a senha continua válida; o vínculo legado não muda.
    assert client.get("/api/v1/session/profile").status_code == 200
    legacy.refresh_from_db()
    assert legacy.password == "legacy-md5"
    assert Client().login(username=user.get_username(), password=NEW_PASSWORD)


def test_password_change_requires_confirmed_legacy_account():
    user, _ = make_account(confirmed=False)
    client = sign_in(user)

    response = client.post(
        "/api/v1/session/password",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        content_type="application/json",
    )

    assert response.status_code == 404
    user.refresh_from_db()
    assert user.check_password(PASSWORD)


def test_password_change_requires_csrf_token():
    user, _ = make_account()
    client = Client(enforce_csrf_checks=True)
    assert client.login(username=user.get_username(), password=PASSWORD)

    response = client.post(
        "/api/v1/session/password",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        content_type="application/json",
    )

    assert response.status_code == 403
    user.refresh_from_db()
    assert user.check_password(PASSWORD)


# ---------------------------------------------------------------- recuperação


def reset_payload(user) -> dict[str, str]:
    return {
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": default_token_generator.make_token(user),
        "new_password1": NEW_PASSWORD,
        "new_password2": NEW_PASSWORD,
    }


def test_reset_accepts_json_and_answers_json():
    user, _ = make_account()
    client = Client()

    response = client.post(
        "/api/v1/session/reset",
        reset_payload(user),
        content_type="application/json",
    )

    assert response.status_code == 200
    assert response.json() == {"detail": "Senha redefinida."}
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)


def test_reset_rejects_invalid_token_with_json():
    user, _ = make_account()
    client = Client()
    payload = reset_payload(user)
    payload["token"] = "invalido"

    response = client.post(
        "/api/v1/session/reset",
        payload,
        content_type="application/json",
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid or expired link"}
    user.refresh_from_db()
    assert user.check_password(PASSWORD)


def test_reset_keeps_html_form_contract():
    """O link do e-mail abre o formulário HTML existente; o JSON é aditivo."""
    user, _ = make_account()
    client = Client()
    payload = reset_payload(user)

    form = client.get(
        "/api/v1/session/reset", {"uid": payload["uid"], "token": payload["token"]}
    )
    response = client.post("/api/v1/session/reset", payload)

    assert form.status_code == 200
    assert "text/html" in form["Content-Type"]
    assert response.status_code == 200
    assert "text/html" in response["Content-Type"]
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
