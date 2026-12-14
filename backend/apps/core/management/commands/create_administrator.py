import os
from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.models import LegacyUser


class Command(BaseCommand):
    help = (
        "Create the first administrator of a new installation. The password comes "
        "from RUNCODES_ADMIN_PASSWORD or a prompt, never from an argument."
    )

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--name", required=True)
        parser.add_argument(
            "--no-input",
            dest="interactive",
            action="store_false",
            help="Fail instead of prompting when the password variable is unset.",
        )

    def handle(self, *args, email, name, interactive=True, **options):
        email, name = email.strip(), name.strip()
        try:
            validate_email(email)
        except ValidationError as error:
            raise CommandError("Informe um e-mail válido.") from error
        if not name or len(name) > 255 or len(email) > 255:
            raise CommandError("Nome e e-mail devem ter de 1 a 255 caracteres.")
        password = os.environ.get("RUNCODES_ADMIN_PASSWORD")
        if password is None:
            if not interactive:
                raise CommandError("Defina RUNCODES_ADMIN_PASSWORD.")
            password = getpass("Senha do administrador: ")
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
                LegacyUser.objects.create(
                    email=email,
                    name=name,
                    password="unused",
                    type=3,
                    creation=timezone.now(),
                    confirmed=True,
                )
                users.create_user(username=email, email=email, password=password)
        except IntegrityError as error:
            raise CommandError("Já existe uma conta com este e-mail.") from error
        self.stdout.write(f"Administrador {email} criado.")
