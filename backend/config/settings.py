import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("RUNCODES_SECRET_KEY", "local-development-only")
DEBUG = os.environ.get("RUNCODES_DEBUG", "0") == "1"
ALLOWED_HOSTS = os.environ.get(
    "RUNCODES_ALLOWED_HOSTS", "localhost,127.0.0.1,app"
).split(",")
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
]
MIDDLEWARE = [
    "apps.core.middleware.RequestMetricsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
# The legacy database stores academic dates as São Paulo wall-clock timestamps.
# Match its PostgreSQL session zone for comparisons between timestamps and NOW().
TIME_ZONE = os.environ.get("RUNCODES_LEGACY_TIME_ZONE", "America/Sao_Paulo")
USE_TZ = True
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "TIME_ZONE": TIME_ZONE,
        "NAME": os.environ.get("RUNCODES_DB_DATABASE", "runcodes"),
        "USER": os.environ.get("RUNCODES_DB_USERNAME", "runcodes"),
        "PASSWORD": os.environ.get("RUNCODES_DB_PASSWORD", ""),
        "HOST": os.environ.get("RUNCODES_DB_HOST", "database"),
        "PORT": os.environ.get("RUNCODES_DB_PORT", "5432"),
        "CONN_MAX_AGE": int(os.environ.get("RUNCODES_DB_CONN_MAX_AGE", "60")),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"options": "-c search_path=public"},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "static/"
RUNCODES_ZIP_INSPECTIONS_PER_MINUTE = max(
    1, int(os.environ.get("RUNCODES_ZIP_INSPECTIONS_PER_MINUTE", "12"))
)
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework.authentication.SessionAuthentication",
        "apps.core.token_auth.BearerTokenAuthentication",
    ),
}
SPECTACULAR_SETTINGS = {
    "TITLE": "mecha.run.codes API",
    "VERSION": "1.0.0",
    "ENUM_NAME_OVERRIDES": {
        "TypeEnum": [(0, 0), (1, 1), (2, 2), (3, 3), (4, 4)],
        "TicketTypeEnum": "apps.core.support.TICKET_TYPES",
        "TicketStatusEnum": "apps.core.support.TICKET_STATUSES",
        "TicketPriorityEnum": "apps.core.support.TICKET_PRIORITIES",
        "AlertTypeEnum": "apps.core.support.ALERT_TYPES",
        "AlertRecipientsEnum": "apps.core.support.ALERT_RECIPIENTS",
        "OfferingMailStatusEnum": "apps.core.models.OfferingMail.Status",
        "ActionPlanKindEnum": "apps.core.models.ActionPlan.Kind",
        "ActionPlanStatusEnum": "apps.core.models.ActionPlan.Status",
    },
}

RUNCODES_STORAGE_ROOT = os.environ.get("RUNCODES_STORAGE_ROOT", "/storage")

GOOGLE_CLIENT_ID = os.environ.get("RUNCODES_GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("RUNCODES_GOOGLE_CLIENT_SECRET", "")
GOOGLE_HOSTED_DOMAIN = os.environ.get("RUNCODES_GOOGLE_HOSTED_DOMAIN", "")
GOOGLE_REDIRECT_URI = os.environ.get("RUNCODES_GOOGLE_REDIRECT_URI", "")
RUNCODES_PUBLIC_HOST = os.environ.get("RUNCODES_PUBLIC_HOST", "127.0.0.1:18090")
RUNCODES_PUBLIC_HTTPS = os.environ.get("RUNCODES_PUBLIC_HTTPS", "0") == "1"
SESSION_COOKIE_SECURE = RUNCODES_PUBLIC_HTTPS
CSRF_COOKIE_SECURE = RUNCODES_PUBLIC_HTTPS
SECURE_CONTENT_TYPE_NOSNIFF = True
if RUNCODES_PUBLIC_HTTPS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = max(0, int(os.environ.get("RUNCODES_HSTS_SECONDS", "31536000")))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    _extra_origins = [
        o.strip()
        for o in os.environ.get("RUNCODES_CSRF_TRUSTED_ORIGINS", "").split(",")
        if o.strip()
    ]
    CSRF_TRUSTED_ORIGINS = list(
        dict.fromkeys([f"https://{RUNCODES_PUBLIC_HOST}", *_extra_origins])
    )
# The legacy Compose network exposes ``smtp4dev``, but the pilot has no SMTP.
# Only an explicit host enables external delivery (see apps.core.teaching_mail).
RUNCODES_SMTP_HOST = os.environ.get("RUNCODES_SMTP_HOST", "").strip()
RUNCODES_SMTP_ENABLED = bool(RUNCODES_SMTP_HOST)
EMAIL_HOST = RUNCODES_SMTP_HOST or "smtp4dev"
EMAIL_PORT = int(os.environ.get("RUNCODES_SMTP_PORT", "25"))
EMAIL_HOST_USER = os.environ.get("RUNCODES_SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("RUNCODES_SMTP_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("RUNCODES_SMTP_TLS", "0") == "1"
EMAIL_USE_SSL = os.environ.get("RUNCODES_SMTP_SSL", "0") == "1"
EMAIL_TIMEOUT = max(1, int(os.environ.get("RUNCODES_SMTP_TIMEOUT", "10")))
DEFAULT_FROM_EMAIL = os.environ.get(
    "RUNCODES_FROM_EMAIL", "mecha.run.codes@example.invalid"
)
SERVER_EMAIL = DEFAULT_FROM_EMAIL
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

RUNCODES_GRADING_METRICS = os.environ.get("RUNCODES_GRADING_METRICS", "0") == "1"
