"""Testes unitários do comando manage.py bootstrap_install (instalação inicial)."""

import io
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase


class BootstrapInstallCommandTests(SimpleTestCase):
    def test_requires_admin_email_and_name(self):
        with (
            patch.dict(os.environ, {}, clear=False),
            self.assertRaises(CommandError),
        ):
            call_command("bootstrap_install", skip_migrate=True)

    def test_creates_university_and_administrator_idempotently(self):
        out = io.StringIO()
        univ = SimpleNamespace(id=10, abbreviation="ITA", name="Instituto Teste")
        legacy_qs = MagicMock()
        legacy_qs.exists.return_value = False
        user_qs = MagicMock()
        user_qs.exists.return_value = False
        mock_user_model = MagicMock()
        mock_user_model.objects.filter.return_value = user_qs
        mock_user_model.side_effect = lambda **kw: SimpleNamespace(**kw)

        with (
            patch.dict(
                os.environ,
                {"RUNCODES_ADMIN_PASSWORD": "StrongInitPass123!"},
                clear=False,
            ),
            patch("apps.core.management.commands.bootstrap_install.call_command") as mock_call,
            patch("apps.core.management.commands.bootstrap_install.transaction.atomic"),
            patch(
                "apps.core.management.commands.bootstrap_install.LegacyUniversity.objects"
            ) as mock_univ_mgr,
            patch(
                "apps.core.management.commands.bootstrap_install.LegacyUser.objects"
            ) as mock_legacy_mgr,
            patch(
                "apps.core.management.commands.bootstrap_install.get_user_model",
                return_value=mock_user_model,
            ),
            patch("apps.core.smtp_config._load_db_settings", return_value=None),
            patch("apps.core.management.commands.bootstrap_install.validate_password"),
        ):
            mock_univ_mgr.filter.return_value.first.return_value = None
            mock_univ_mgr.create.return_value = univ
            mock_legacy_mgr.filter.return_value = legacy_qs

            call_command(
                "bootstrap_install",
                university_abbr="ITA",
                university_name="Instituto Teste",
                identifier_label="Matrícula",
                admin_email="admin@example.invalid",
                admin_name="Admin Inicial",
                stdout=out,
            )

        mock_call.assert_called_once_with("migrate", interactive=False, verbosity=0)
        mock_univ_mgr.create.assert_called_once()
        mock_legacy_mgr.create.assert_called_once()
        created_legacy = mock_legacy_mgr.create.call_args.kwargs
        self.assertEqual(created_legacy["email"], "admin@example.invalid")
        self.assertEqual(created_legacy["type"], 3)
        self.assertTrue(created_legacy["confirmed"])
        self.assertEqual(created_legacy["university_id"], univ.id)
        mock_user_model.objects.create_user.assert_called_once_with(
            username="admin@example.invalid",
            email="admin@example.invalid",
            password="StrongInitPass123!",
        )
        self.assertIn("admin@example.invalid", out.getvalue())

    def test_rerun_when_admin_already_exists_succeeds_idempotently(self):
        out = io.StringIO()
        univ = SimpleNamespace(id=1, abbreviation="ITA", name="Instituto Teste")
        existing_legacy = MagicMock()
        existing_legacy.exists.return_value = True
        existing_user = MagicMock()
        existing_user.exists.return_value = True
        mock_user_model = MagicMock()
        mock_user_model.objects.filter.return_value = existing_user

        with (
            patch("apps.core.management.commands.bootstrap_install.transaction.atomic"),
            patch(
                "apps.core.management.commands.bootstrap_install.LegacyUniversity.objects"
            ) as mock_univ_mgr,
            patch(
                "apps.core.management.commands.bootstrap_install.LegacyUser.objects"
            ) as mock_legacy_mgr,
            patch(
                "apps.core.management.commands.bootstrap_install.get_user_model",
                return_value=mock_user_model,
            ),
            patch("apps.core.smtp_config._load_db_settings", return_value=None),
        ):
            mock_univ_mgr.filter.return_value.first.return_value = univ
            mock_legacy_mgr.filter.return_value = existing_legacy

            call_command(
                "bootstrap_install",
                skip_migrate=True,
                university_abbr="ITA",
                university_name="Instituto Teste",
                admin_email="admin@example.invalid",
                admin_name="Admin Inicial",
                stdout=out,
            )

        mock_univ_mgr.create.assert_not_called()
        mock_legacy_mgr.create.assert_not_called()
        mock_user_model.objects.create_user.assert_not_called()
        self.assertIn("já existe", out.getvalue())
