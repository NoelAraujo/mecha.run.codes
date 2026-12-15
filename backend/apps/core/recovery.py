import json
from binascii import Error as Base64Error

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import LegacyUser


class RecoveryData(serializers.Serializer):
    email = serializers.EmailField()


@method_decorator(csrf_protect, name="dispatch")
class RecoveryView(APIView):
    authentication_classes = ()

    @extend_schema(request=RecoveryData, responses={202: None})
    def post(self, request):
        data = RecoveryData(data=request.data)
        data.is_valid(raise_exception=True)
        form = PasswordResetForm(data.validated_data)
        if form.is_valid():
            form.save(
                domain_override=settings.RUNCODES_PUBLIC_HOST,
                use_https=settings.RUNCODES_PUBLIC_HTTPS,
                email_template_name="core/recovery_email.txt",
                subject_template_name="core/recovery_subject.txt",
            )
        return Response(status=202)


def _reset_payload(request):
    """Campos do reset: formulário do e-mail (POST) ou JSON da SPA.

    O link enviado por ``core/recovery_email.txt`` abre o formulário HTML, que
    continua sendo o contrato do e-mail. A tela ``#/redefinir`` envia o mesmo
    contrato em JSON para não precisar interpretar a página de conclusão.
    """
    if request.content_type != "application/json":
        return request.POST
    try:
        data = json.loads(request.body or b"{}")
    except TypeError, ValueError:
        return None
    return data if isinstance(data, dict) else None


@never_cache
@require_http_methods(["GET", "POST"])
def reset_password(request):
    if request.method == "GET":
        response = render(
            request,
            "core/reset_password.html",
            {
                "uid": request.GET.get("uid", ""),
                "token": request.GET.get("token", ""),
            },
        )
        response["Referrer-Policy"] = "no-referrer"
        return response

    payload = _reset_payload(request)
    if payload is None:
        return JsonResponse({"detail": "Corpo inválido."}, status=400)
    wants_json = request.content_type == "application/json"
    model = get_user_model()
    try:
        uid = model._meta.pk.to_python(
            urlsafe_base64_decode(str(payload.get("uid", ""))).decode()
        )
    except ValueError, OverflowError, UnicodeError, Base64Error, ValidationError:
        return JsonResponse({"detail": "Invalid or expired link"}, status=400)

    # Validate after taking the row lock so a concurrent reset sees the new hash.
    with transaction.atomic():
        user = model.objects.select_for_update().filter(pk=uid, is_active=True).first()
        if user is None or not default_token_generator.check_token(
            user, str(payload.get("token", ""))
        ):
            return JsonResponse({"detail": "Invalid or expired link"}, status=400)
        form = SetPasswordForm(user, payload)
        if not form.is_valid():
            return JsonResponse({"errors": form.errors.get_json_data()}, status=400)
        pending = not user.has_usable_password()
        form.save()
        if pending:
            # Only an invitation leaves an active Django user with no password.
            LegacyUser.objects.filter(email=user.get_username()).update(confirmed=True)
    if wants_json:
        return JsonResponse({"detail": "Senha redefinida."})
    return render(request, "core/reset_complete.html")
