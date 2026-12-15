"""Bootstrap idempotente para instalação inicial do mecha.run.codes."""

import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from apps.core.models import LegacyUniversity, LegacyUser
from apps.core.smtp_config import get_effective_smtp_config


class Command(BaseCommand):
    help = (
        "Executa migrações, cria (ou reutiliza) a instituição padrão e garante "
        "a conta do primeiro administrador de forma idempotente."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--skip-migrate",
            action="store_true",
            default=False,
            help="Não executa manage.py migrate antes do bootstrap.",
        )
        parser.add_argument(
            "--university-abbr",
            default="",
            help="Sigla da instituição (fallback: RUNCODES_INIT_UNIVERSITY_ABBR).",
        )
        parser.add_argument(
            "--university-name",
            default="",
            help="Nome da instituição (fallback: RUNCODES_INIT_UNIVERSITY_NAME).",
        )
        parser.add_argument(
            "--identifier-label",
            default="",
            help=(
                "Rótulo do identificador acadêmico, ex.: Matrícula / NUSP / RA "
                "(fallback: RUNCODES_INIT_IDENTIFIER_LABEL)."
            ),
        )
        parser.add_argument(
            "--admin-email",
            default="",
            help="E-mail do administrador inicial (fallback: RUNCODES_INIT_ADMIN_EMAIL).",
        )
        parser.add_argument(
            "--admin-name",
            default="",
            help="Nome do administrador inicial (fallback: RUNCODES_INIT_ADMIN_NAME).",
        )

    def handle(self, *args, **options):
        univ_abbr = (
            options["university_abbr"]
            or os.environ.get("RUNCODES_INIT_UNIVERSITY_ABBR", "")
        ).strip()
        univ_name = (
            options["university_name"]
            or os.environ.get("RUNCODES_INIT_UNIVERSITY_NAME", "")
        ).strip()
        identifier_label = (
            options["identifier_label"]
            or os.environ.get("RUNCODES_INIT_IDENTIFIER_LABEL", "Matrícula")
        ).strip()
        admin_email = (
            options["admin_email"]
            or os.environ.get("RUNCODES_INIT_ADMIN_EMAIL", "")
        ).strip().lower()
        admin_name = (
            options["admin_name"]
            or os.environ.get("RUNCODES_INIT_ADMIN_NAME", "")
        ).strip()

        if not admin_email or not admin_name:
            raise CommandError(
                "Informe --admin-email e --admin-name (ou defina "
                "RUNCODES_INIT_ADMIN_EMAIL e RUNCODES_INIT_ADMIN_NAME)."
            )
        try:
            validate_email(admin_email)
        except ValidationError as error:
            raise CommandError("Informe um e-mail de administrador válido.") from error

        if len(admin_email) > 255 or len(admin_name) > 255:
            raise CommandError("Nome e e-mail devem ter até 255 caracteres.")

        if univ_abbr and not univ_name:
            univ_name = univ_abbr
        elif univ_name and not univ_abbr:
            univ_abbr = univ_name[:20].upper()

        if not options["skip_migrate"]:
            call_command("migrate", interactive=False, verbosity=0)

        user_model = get_user_model()
        university = None
        created_univ = False
        created_admin = False

        with transaction.atomic():
            if univ_abbr:
                university = LegacyUniversity.objects.filter(
                    abbreviation__iexact=univ_abbr
                ).first()
                if university is None:
                    university = LegacyUniversity.objects.create(
                        abbreviation=univ_abbr[:45],
                        name=univ_name[:255],
                        student_identifier_text=identifier_label[:45] or None,
                    )
                    created_univ = True

            legacy_exists = LegacyUser.objects.filter(
                email__iexact=admin_email
            ).exists()
            django_exists = user_model.objects.filter(
                username__iexact=admin_email
            ).exists()

            if not legacy_exists or not django_exists:
                password = os.environ.get("RUNCODES_ADMIN_PASSWORD", "")
                if not password:
                    raise CommandError(
                        "Defina RUNCODES_ADMIN_PASSWORD para criar o "
                        "administrador inicial."
                    )
                try:
                    validate_password(
                        password, user_model(username=admin_email, email=admin_email)
                    )
                except ValidationError as error:
                    raise CommandError(" ".join(error.messages)) from error

                if not legacy_exists:
                    LegacyUser.objects.create(
                        email=admin_email,
                        name=admin_name,
                        password="unused",
                        type=3,
                        creation=timezone.now(),
                        confirmed=True,
                        university_id=university.id if university is not None else None,
                    )
                if not django_exists:
                    user_model.objects.create_user(
                        username=admin_email,
                        email=admin_email,
                        password=password,
                    )
                created_admin = True

        if university is not None:
            status_univ = "criada" if created_univ else "reutilizada"
            self.stdout.write(
                f"Instituição {university.abbreviation} ({university.name}) {status_univ}."
            )
        if created_admin:
            self.stdout.write(f"Administrador {admin_email} criado.")
        else:
            self.stdout.write(
                f"Administrador {admin_email} já existe; mantido sem alterações."
            )

        smtp_cfg = get_effective_smtp_config()
        scheme = "https" if settings.RUNCODES_PUBLIC_HTTPS else "http"
        self.stdout.write(
            f"URL pública: {scheme}://{settings.RUNCODES_PUBLIC_HOST}/"
        )
        if smtp_cfg.configured:
            self.stdout.write(
                f"SMTP ativo ({smtp_cfg.source}): {smtp_cfg.host}:{smtp_cfg.port}"
            )
        else:
            self.stdout.write(
                "SMTP ainda não configurado (pode ser configurado em #/admin/smtp)."
            )
