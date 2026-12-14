from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .identity import google_enabled


class SignInData(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class CsrfToken(serializers.Serializer):
    csrf_token = serializers.CharField()


class SessionConfig(CsrfToken):
    """Bootstrap da tela pública: token CSRF e se o login Google está ativo."""

    google_enabled = serializers.BooleanField()


class SessionTokenView(APIView):
    authentication_classes = ()

    @extend_schema(responses=SessionConfig)
    def get(self, request):
        return Response(
            {
                "csrf_token": get_token(request._request),
                "google_enabled": google_enabled(),
            }
        )


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes = ()

    @extend_schema(request=SignInData, responses={200: CsrfToken, 401: None})
    def post(self, request):
        credentials = SignInData(data=request.data)
        credentials.is_valid(raise_exception=True)
        account = authenticate(
            request,
            username=credentials.validated_data["email"],
            password=credentials.validated_data["password"],
        )
        if account is None:
            return Response({"detail": "Invalid credentials"}, status=401)
        login(request._request, account)
        return Response({"csrf_token": get_token(request._request)})


@method_decorator(csrf_protect, name="dispatch")
class LogoutView(APIView):
    authentication_classes = ()

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        logout(request._request)
        return Response(status=204)
