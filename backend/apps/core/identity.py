from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.django_client import OAuth
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.hashers import make_password
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect
from django.views.decorators.http import require_GET

from .models import LegacyUser


def google_enabled() -> bool:
    """Google sign-in only works when every credential the flow needs is set."""
    return all(
        (
            settings.GOOGLE_CLIENT_ID,
            settings.GOOGLE_CLIENT_SECRET,
            settings.GOOGLE_HOSTED_DOMAIN,
            settings.GOOGLE_REDIRECT_URI,
        )
    )


def google_client():
    if not google_enabled():
        raise Http404
    oauth = OAuth()
    return oauth.register(
        "google",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email", "code_challenge_method": "S256"},
    )


@require_GET
def google_login(request):
    return google_client().authorize_redirect(
        request, settings.GOOGLE_REDIRECT_URI, hd=settings.GOOGLE_HOSTED_DOMAIN
    )


@require_GET
def google_callback(request):
    client = google_client()
    try:
        claims = client.authorize_access_token(request).get("userinfo", {})
    except OAuthError:
        return HttpResponseBadRequest("Identity verification failed")
    email = claims.get("email", "")
    if (
        not isinstance(email, str)
        or not email
        or claims.get("email_verified") is not True
    ):
        return HttpResponseBadRequest("Identity verification failed")
    if claims.get("hd") != settings.GOOGLE_HOSTED_DOMAIN:
        return HttpResponseBadRequest("Identity verification failed")
    if not LegacyUser.objects.filter(email=email, confirmed=True).exists():
        return HttpResponseBadRequest("Identity verification failed")
    account, _ = get_user_model().objects.get_or_create(
        username=email, defaults={"email": email, "password": make_password(None)}
    )
    if not account.is_active:
        return HttpResponseBadRequest("Identity verification failed")
    login(request, account)
    return redirect("/")
