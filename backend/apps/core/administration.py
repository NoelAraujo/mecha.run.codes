from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response

from .academic import AcademicView
from .models import LegacySubmission, LegacyUniversity, LegacyUser
from .smtp_config import get_effective_smtp_config, open_runtime_smtp_connection
from .teaching import UniversityList
from .teaching_results import TeachingSubmissionData


class AccountData(serializers.ModelSerializer):
    type = serializers.ChoiceField(choices=(0, 1, 2, 3, 4))

    class Meta:
        model = LegacyUser
        fields = ("email", "name", "type", "confirmed", "university_id")
        read_only_fields = ("email",)

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=validated_data.keys())
        return instance

    def validate_university_id(self, value):
        if value is not None and not LegacyUniversity.objects.filter(pk=value).exists():
            raise ValidationError("Selecione uma instituição existente.")
        return value


class InviteData(AccountData):
    email = serializers.EmailField(max_length=255)
    type = serializers.ChoiceField(choices=(0, 1, 2, 3, 4), default=2)

    class Meta(AccountData.Meta):
        read_only_fields = ("confirmed",)


class MailUnavailable(APIException):
    status_code = 503
    default_detail = "Não foi possível enviar o convite. Tente novamente."


def send_invitation(account):
    """Mail a one-use link; a new unusable password voids any earlier link."""
    account.set_password(None)
    account.save(update_fields=["password"])
    context = {
        "protocol": "https" if settings.RUNCODES_PUBLIC_HTTPS else "http",
        "domain": settings.RUNCODES_PUBLIC_HOST,
        "uid": urlsafe_base64_encode(force_bytes(account.pk)),
        "token": default_token_generator.make_token(account),
    }
    try:
        effective = get_effective_smtp_config()
        send_mail(
            render_to_string("core/invite_subject.txt", context).strip(),
            render_to_string("core/invite_email.txt", context),
            effective.from_email or settings.DEFAULT_FROM_EMAIL,
            [account.email],
            connection=open_runtime_smtp_connection(effective, fail_silently=False),
        )
    except OSError as error:
        raise MailUnavailable from error


class AdministrationView(AcademicView):
    permission_classes = UniversityList.permission_classes


class AdminAccounts(AdministrationView):
    @extend_schema(
        parameters=[
            OpenApiParameter("search", OpenApiTypes.STR, description="Nome ou e-mail")
        ],
        responses=AccountData(many=True),
    )
    def get(self, request):
        search = request.query_params.get("search", "").strip()
        if len(search) > 255:
            raise ValidationError("A busca deve ter até 255 caracteres.")
        accounts = LegacyUser.objects.filter(
            Q(name__icontains=search) | Q(email__icontains=search)
        )
        return Response(
            AccountData(accounts.order_by("name", "email")[:100], many=True).data
        )

    @extend_schema(request=InviteData, responses={201: AccountData})
    def post(self, request):
        data = InviteData(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"].strip()
        users = get_user_model().objects
        try:
            with transaction.atomic():
                if (
                    LegacyUser.objects.filter(email__iexact=email).exists()
                    or users.filter(username__iexact=email).exists()
                ):
                    raise ValidationError(
                        {"email": "Já existe uma conta com este e-mail."}
                    )
                account = LegacyUser.objects.create(
                    **{**data.validated_data, "email": email},
                    password="unused",
                    creation=timezone.now(),
                    confirmed=False,
                )
                send_invitation(users.create_user(username=email, email=email))
        except IntegrityError:
            raise ValidationError({"email": "Já existe uma conta com este e-mail."})
        return Response(AccountData(account).data, status=201)


class AdminAccountInvite(AdministrationView):
    @extend_schema(request=None, responses={202: None})
    def post(self, request, email):
        with transaction.atomic():
            account = get_object_or_404(
                get_user_model().objects.select_for_update(), username=email
            )
            if account.has_usable_password():
                raise ValidationError("Esta conta já foi ativada.")
            send_invitation(account)
        return Response(status=202)


class AdminAccountDetail(AdministrationView):
    @extend_schema(request=AccountData, responses=AccountData)
    def patch(self, request, email):
        with transaction.atomic():
            # Concurrent permission changes serialize on the current administrators.
            administrators = list(
                LegacyUser.objects.select_for_update()
                .filter(type__gte=3, confirmed=True)
                .order_by("email")
                .values_list("email", flat=True)
            )
            actor = request.user.get_username()
            if actor not in administrators:
                raise PermissionDenied
            account = get_object_or_404(
                LegacyUser.objects.select_for_update(), email=email
            )
            data = AccountData(account, data=request.data, partial=True)
            data.is_valid(raise_exception=True)
            role = data.validated_data.get("type", account.type)
            confirmed = data.validated_data.get("confirmed", account.confirmed)
            if actor == email and (role != account.type or not confirmed):
                raise ValidationError(
                    "Sua própria conta deve manter o papel e o acesso."
                )
            data.save()
        return Response(data.data)


class ActivityData(TeachingSubmissionData):
    class Meta(TeachingSubmissionData.Meta):
        fields = (*TeachingSubmissionData.Meta.fields, "exercise_id")


class AdminActivity(AdministrationView):
    @extend_schema(responses=ActivityData(many=True))
    def get(self, request):
        submissions = LegacySubmission.objects.order_by("-id")[:100]
        return Response(ActivityData(submissions, many=True).data)
