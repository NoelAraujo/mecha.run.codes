"""Contratos da configuração de SMTP pela administração (sem depender do PostgreSQL)."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core.models import SmtpSettings
from apps.core.smtp_config import (
    AdminSmtpConfigView,
    AdminSmtpTestView,
    decrypt_smtp_secret,
    encrypt_smtp_secret,
    get_effective_smtp_config,
)


def _req(method: str, path: str, data=None, *, admin: bool = True):
    factory = APIRequestFactory()
    fn = getattr(factory, method)
    request = fn(path, data or {}, format="json")
    user = SimpleNamespace(
        is_authenticated=True,
        get_username=lambda: "admin@example.invalid" if admin else "prof@example.invalid",
    )
    force_authenticate(request, user=user)
    return request


class SmtpSecretCryptoTests(SimpleTestCase):
    def test_encrypt_and_decrypt_round_trip_never_exposes_plaintext(self):
        token = encrypt_smtp_secret("minha-senha-super-secreta")
        self.assertTrue(token)
        self.assertNotIn("minha-senha-super-secreta", token)
        self.assertEqual(decrypt_smtp_secret(token), "minha-senha-super-secreta")

    def test_empty_secret_returns_empty_string(self):
        self.assertEqual(encrypt_smtp_secret(""), "")
        self.assertEqual(decrypt_smtp_secret(""), "")

    def test_corrupted_ciphertext_returns_empty_string_safely(self):
        self.assertEqual(decrypt_smtp_secret("not-a-valid-fernet-token"), "")


class EffectiveSmtpResolutionTests(SimpleTestCase):
    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="smtp.env.invalid",
        EMAIL_PORT=587,
        EMAIL_HOST_USER="env@env.invalid",
        EMAIL_HOST_PASSWORD="env-password",
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=False,
        DEFAULT_FROM_EMAIL="no-reply@env.invalid",
        RUNCODES_SMTP_TIMEOUT=15,
    )
    def test_falls_back_to_env_when_no_db_override(self):
        with patch("apps.core.smtp_config._load_db_settings", return_value=None):
            cfg = get_effective_smtp_config()
        self.assertEqual(cfg.source, "env")
        self.assertTrue(cfg.configured)
        self.assertEqual(cfg.host, "smtp.env.invalid")
        self.assertEqual(cfg.port, 587)
        self.assertEqual(cfg.username, "env@env.invalid")
        self.assertEqual(cfg.password, "env-password")
        self.assertTrue(cfg.has_password)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
        EMAIL_HOST="",
    )
    def test_db_override_takes_precedence_over_env(self):
        record = SmtpSettings(
            id=1,
            enabled=True,
            host="smtp.example.invalid",
            port=587,
            username="mecha@example.invalid",
            password_encrypted=encrypt_smtp_secret("db-secret"),
            use_tls=True,
            use_ssl=False,
            from_email="mecha@example.invalid",
            timeout=20,
            updated_by="admin@example.invalid",
        )
        with patch("apps.core.smtp_config._load_db_settings", return_value=record):
            cfg = get_effective_smtp_config()
        self.assertEqual(cfg.source, "database")
        self.assertTrue(cfg.configured)
        self.assertEqual(cfg.host, "smtp.example.invalid")
        self.assertEqual(cfg.password, "db-secret")
        self.assertTrue(cfg.has_password)


class AdminSmtpApiTests(SimpleTestCase):
    def test_get_never_exposes_raw_password(self):
        record = SmtpSettings(
            id=1,
            enabled=True,
            host="smtp.example.invalid",
            port=587,
            username="mecha@example.invalid",
            password_encrypted=encrypt_smtp_secret("segredo-123"),
            use_tls=True,
            use_ssl=False,
            from_email="mecha@example.invalid",
            timeout=15,
            updated_by="admin@example.invalid",
        )
        with (
            patch("apps.core.smtp_config.IsInstitutionAdmin.has_permission", return_value=True),
            patch("apps.core.smtp_config._load_db_settings", return_value=record),
        ):
            resp = AdminSmtpConfigView.as_view()(_req("get", "/api/v1/administration/smtp"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["source"], "database")
        self.assertTrue(resp.data["has_password"])
        self.assertNotIn("password", resp.data)
        self.assertNotIn("password_encrypted", resp.data)
        self.assertNotIn("segredo-123", str(resp.data))

    def test_put_rejects_tls_and_ssl_enabled_simultaneously(self):
        with patch("apps.core.smtp_config.IsInstitutionAdmin.has_permission", return_value=True):
            resp = AdminSmtpConfigView.as_view()(
                _req(
                    "put",
                    "/api/v1/administration/smtp",
                    {
                        "host": "smtp.example.invalid",
                        "port": 465,
                        "use_tls": True,
                        "use_ssl": True,
                    },
                )
            )
        self.assertEqual(resp.status_code, 400)

    def test_post_test_check_only_opens_and_closes_connection(self):
        conn = MagicMock()
        with (
            patch("apps.core.smtp_config.IsInstitutionAdmin.has_permission", return_value=True),
            patch(
                "apps.core.smtp_config.get_effective_smtp_config",
                return_value=SimpleNamespace(
                    source="database",
                    configured=True,
                    host="smtp.example.invalid",
                    port=587,
                    username="mecha@example.invalid",
                    password="ok",
                    has_password=True,
                    use_tls=True,
                    use_ssl=False,
                    from_email="mecha@example.invalid",
                    timeout=15,
                ),
            ),
            patch("apps.core.smtp_config.open_runtime_smtp_connection", return_value=conn),
        ):
            resp = AdminSmtpTestView.as_view()(
                _req("post", "/api/v1/administration/smtp/test", {"check_only": True})
            )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["ok"])
        conn.open.assert_called_once()
        conn.close.assert_called_once()
