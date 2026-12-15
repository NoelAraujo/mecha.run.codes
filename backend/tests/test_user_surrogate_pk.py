"""Migração de users.email para users.id (PK substituta) e troca de e-mail em #/perfil."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core.models import (
    ApiToken,
    CliAuthCode,
    LegacyAlert,
    LegacyEnrollment,
    LegacyExercise,
    LegacySubmission,
    LegacyTicket,
    LegacyUser,
)
from apps.core.profile import SessionEmailView


def _post(path: str, data: dict, user):
    factory = APIRequestFactory()
    req = factory.post(path, data, format="json")
    force_authenticate(req, user=user)
    return req


class UserSurrogatePkModelTests(SimpleTestCase):
    def test_legacy_user_uses_surrogate_id_pk_and_unique_email(self):
        self.assertEqual(LegacyUser._meta.pk.name, "id")
        email_field = LegacyUser._meta.get_field("email")
        self.assertFalse(email_field.primary_key)
        self.assertTrue(email_field.unique)

    def test_dependent_models_reference_user_id_fk(self):
        for model in (
            LegacyEnrollment,
            LegacySubmission,
            LegacyExercise,
            LegacyAlert,
            LegacyTicket,
            ApiToken,
            CliAuthCode,
        ):
            with self.subTest(model=model.__name__):
                field = model._meta.get_field("user")
                self.assertEqual(field.related_model, LegacyUser)
                self.assertEqual(field.column, "user_id")


class SessionEmailChangeTests(SimpleTestCase):
    def _django_user(self, email="prof@example.invalid", password_ok=True):
        user = MagicMock()
        user.is_authenticated = True
        user.username = email
        user.email = email
        user.get_username.return_value = email
        user.check_password.return_value = password_ok
        return user

    def test_rejects_wrong_current_password(self):
        user = self._django_user(password_ok=False)
        account = SimpleNamespace(id=1, email="prof@example.invalid", confirmed=True)
        with patch("apps.core.profile.legacy_account", return_value=account):
            resp = SessionEmailView.as_view()(
                _post(
                    "/api/v1/session/email",
                    {"current_password": "wrong", "new_email": "novo@example.invalid"},
                    user,
                )
            )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("current_password", resp.data)

    def test_rejects_duplicate_email(self):
        user = self._django_user(password_ok=True)
        account = SimpleNamespace(id=1, email="prof@example.invalid", confirmed=True)
        with (
            patch("apps.core.profile.legacy_account", return_value=account),
            patch("apps.core.profile.transaction.atomic"),
            patch("apps.core.profile.LegacyUser.objects") as mock_legacy,
        ):
            mock_legacy.select_for_update.return_value = mock_legacy
            mock_legacy.filter.return_value.exclude.return_value.exists.return_value = True
            with patch("apps.core.profile.get_object_or_404", return_value=account):
                resp = SessionEmailView.as_view()(
                    _post(
                        "/api/v1/session/email",
                        {
                            "current_password": "ok",
                            "new_email": "existente@example.invalid",
                        },
                        user,
                    )
                )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("new_email", resp.data)

    @override_settings(RUNCODES_SMTP_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend")
    def test_updates_email_atomically_and_sends_notification_when_smtp_enabled(self):
        user = self._django_user(password_ok=True)
        account = MagicMock(
            id=1,
            pk=1,
            email="prof@example.invalid",
            name="Prof",
            identifier="",
            university_id=None,
            confirmed=True,
        )
        with (
            patch("apps.core.profile.legacy_account", return_value=account),
            patch("apps.core.profile.transaction.atomic"),
            patch("apps.core.profile.LegacyUser.objects") as mock_legacy,
            patch("apps.core.profile.get_user_model") as mock_um,
            patch("apps.core.profile.get_object_or_404", return_value=account),
            patch("apps.core.profile._sync_audit_emails") as mock_sync,
            patch("apps.core.smtp_config._load_db_settings", return_value=None),
            patch("apps.core.profile.send_mail") as mock_send,
        ):
            mock_legacy.select_for_update.return_value = mock_legacy
            mock_legacy.filter.return_value.exclude.return_value.exists.return_value = False
            mock_um.return_value.objects.filter.return_value.exclude.return_value.exists.return_value = False
            resp = SessionEmailView.as_view()(
                _post(
                    "/api/v1/session/email",
                    {"current_password": "ok", "new_email": "novo@example.invalid"},
                    user,
                )
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(account.email, "novo@example.invalid")
        self.assertEqual(user.username, "novo@example.invalid")
        self.assertEqual(user.email, "novo@example.invalid")
        mock_sync.assert_called_once_with("prof@example.invalid", "novo@example.invalid")
        mock_send.assert_called_once()
