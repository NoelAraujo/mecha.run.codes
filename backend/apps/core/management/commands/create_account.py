import os
from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.models import LegacyUniversity, LegacyUser

ROLES = {
    "aluno": 0,
    "monitor": 1,
    "professor": 2,
    "administrador": 3,
}

ROLE_LABELS = ", ".join(ROLES)


class Command(BaseCommand):
    help = (
        "Create a confirmed account with a local password, without sending email. "
        "Use this for a closed pilot with no SMTP; the password comes from "
        "RUNCODES_ACCOUNT_PASSWORD or a prompt, never from an argument."
    )

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--name", required=True)
        parser.add_argument(
            "--role",
            choices=ROLES,
            default="aluno",
            help=f"Um de: {ROLE_LABELS}.",
        )
        parser.add_argument(
            "--university",
            type=int,
            default=None,
            help="ID opcional da instituição do cadastro acadêmico.",
        )
        parser.add_argument(
            "--no-input",
            dest="interactive",
            action="store_false",
            help="Fail instead of prompting when RUNCODES_ACCOUNT_PASSWORD is unset.",
        )

    def handle(
        self, *args, email, name, role, university=None, interactive=True, **options
    ):
        email, name = email.strip(), name.strip()
        try:
            validate_email(email)
        except ValidationError as error:
            raise CommandError("Informe um e-mail válido.") from error
        if not name or len(name) > 255 or len(email) > 255:
            raise CommandError("Nome e e-mail devem ter de 1 a 255 caracteres.")
        if (
            university is not None
            and not LegacyUniversity.objects.filter(pk=university).exists()
        ):
            raise CommandError("A instituição informada não existe.")
        password = os.environ.get("RUNCODES_ACCOUNT_PASSWORD")
        if password is None:
            if not interactive:
                raise CommandError("Defina RUNCODES_ACCOUNT_PASSWORD.")
            password = getpass("Senha da conta: ")
            if getpass("Repita a senha: ") != password:
                raise CommandError("As senhas não coincidem.")
        users = get_user_model().objects
        try:
            validate_password(password, users.model(username=email, email=email))
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        try:
            with transaction.atomic():
                if (
                    LegacyUser.objects.filter(email__iexact=email).exists()
                    or users.filter(username__iexact=email).exists()
                ):
                    raise CommandError("Já existe uma conta com este e-mail.")
                account = LegacyUser.objects.create(
                    email=email,
                    name=name,
                    password="unused",
                    type=ROLES[role],
                    creation=timezone.now(),
                    confirmed=True,
                    university_id=university,
                )
                users.create_user(username=email, email=email, password=password)
        except IntegrityError as error:
            raise CommandError("Já existe uma conta com este e-mail.") from error
        self.stdout.write(
            f"Conta {email} criada como {role} (type={account.type}), confirmada e "
            "com senha local. Nenhum e-mail foi enviado."
        )
