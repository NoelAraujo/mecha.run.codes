from unittest.mock import patch

from django.test import Client, SimpleTestCase, override_settings
from django.urls import reverse


class SessionTests(SimpleTestCase):
    def test_login_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("login"), {"email": "student@example.invalid"})
        self.assertEqual(response.status_code, 403)

    def test_invalid_login_returns_generic_error(self):
        with patch("apps.core.sessions.authenticate", return_value=None):
            response = self.client.post(
                reverse("login"),
                {"email": "student@example.invalid", "password": "invalid"},
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "Invalid credentials"})

    def test_password_recovery_dispatches_without_disclosing_account(self):
        with patch("apps.core.recovery.PasswordResetForm.save") as send:
            response = self.client.post(
                "/api/v1/session/recovery",
                {"email": "student@example.invalid"},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 202)
        send.assert_called_once()

    def test_google_is_disabled_without_configuration(self):
        self.assertEqual(self.client.get("/api/v1/session/google").status_code, 404)

    def test_csrf_endpoint_announces_google_only_when_configured(self):
        # A tela pública de entrada precisa saber se o botão Google existe antes
        # de autenticar; o token CSRF já inicializa a SPA.
        self.assertFalse(
            self.client.get("/api/v1/session/csrf").json()["google_enabled"]
        )
        with override_settings(
            GOOGLE_CLIENT_ID="client-id",
            GOOGLE_CLIENT_SECRET="client-secret",
            GOOGLE_HOSTED_DOMAIN="example.invalid",
            GOOGLE_REDIRECT_URI="https://example.invalid/api/v1/session/google/callback",
        ):
            self.assertTrue(
                self.client.get("/api/v1/session/csrf").json()["google_enabled"]
            )
