"""Outbox and delivery for class mail.

The legacy PHP action ``OfferingsController::email`` sends one message per
enrollment of the offering (excluding legacy ``test.run.codes`` accounts). The
Python pilot has no SMTP by default, so every request first records the message
in ``OfferingMail``. ``send_mail`` is only called when a delivery backend is
explicitly available; otherwise the row stays ``pending`` and the API says so
in the response. A delivery error is recorded as ``failed``. No code path
pretends that a message was delivered.

Backends considered able to deliver:

- ``django.core.mail.backends.locmem.EmailBackend`` — used by the tests; it
  records messages in ``django.core.mail.outbox`` and never touches a network.
- ``django.core.mail.backends.smtp.EmailBackend`` — only when
  ``RUNCODES_SMTP_ENABLED`` is true, which requires an explicit
  ``RUNCODES_SMTP_HOST``.
"""

import smtplib

from django.conf import settings
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from .academic import AcademicView
from .models import LegacyEnrollment, LegacyOffering, OfferingMail
from .smtp_config import get_effective_smtp_config, open_runtime_smtp_connection
from .teaching import require_teacher

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
LOCMEM_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
LEGACY_TEST_DOMAIN = "test.run.codes"
MAX_SUBJECT = 200
MAX_MESSAGE = 100_000
MAX_OUTBOX_ITEMS = 100
MAX_ERROR = 500


def delivery_backend() -> str | None:
    """Return the backend that will actually be used, or ``None``.

    ``None`` is the pilot default: the message is stored as pending and is not
    sent. ``console``/``file``/``dummy`` backends are intentionally not treated
    as delivery; they would make the API claim an external send that did not
    happen.
    """
    backend = settings.EMAIL_BACKEND
    if backend == LOCMEM_BACKEND:
        return "locmem"
    if get_effective_smtp_config().configured:
        return "smtp"
    if backend == SMTP_BACKEND and getattr(settings, "RUNCODES_SMTP_ENABLED", False):
        return "smtp"
    return None


def smtp_configured() -> bool:
    """External SMTP is configured and usable for this process."""
    return delivery_backend() == "smtp"


def class_recipients(offering_id: int) -> list[str]:
    """Active enrolled e-mails, mirroring the legacy test-account filter.

    Banned participants lose access to the class, so they are not recipients.
    The legacy filter for ``test.run.codes`` addresses is preserved because the
    smoke accounts use it.
    """
    emails = (
        LegacyEnrollment.objects.filter(
            offering_id=offering_id, user__confirmed=True
        )
        .exclude(banned=True)
        .exclude(user__email__icontains=LEGACY_TEST_DOMAIN)
        .order_by("user__email")
        .values_list("user__email", flat=True)
    )
    return list(dict.fromkeys(emails))


def effective_subject(offering: LegacyOffering, subject: str) -> str:
    """Prefix used by the PHP action, rebranded for mecha.run.codes."""
    title = offering.course.title if offering.course_id else ""
    return f"[mecha.run.codes - {title}] {subject}".strip()[:255]


class OfferingMailInput(serializers.Serializer):
    subject = serializers.CharField(
        max_length=MAX_SUBJECT, allow_blank=False, trim_whitespace=True
    )
    message = serializers.CharField(
        max_length=MAX_MESSAGE, allow_blank=False, trim_whitespace=False
    )

    def validate_subject(self, value):
        if "\n" in value or "\r" in value:
            raise serializers.ValidationError("O assunto deve ocupar uma linha.")
        return value.strip()


class OfferingMailData(serializers.ModelSerializer):
    class Meta:
        model = OfferingMail
        fields = (
            "id",
            "requested_by",
            "subject",
            "message",
            "recipients",
            "status",
            "delivery_backend",
            "error",
            "created_at",
            "sent_at",
        )


class OfferingMailOutboxData(serializers.Serializer):
    smtp_configured = serializers.BooleanField()
    delivery_backend = serializers.ChoiceField(
        choices=("smtp", "locmem"), allow_null=True
    )
    items = OfferingMailData(many=True)


class OfferingMailResultData(OfferingMailData):
    smtp_configured = serializers.BooleanField()
    delivery_backend = serializers.ChoiceField(
        choices=("smtp", "locmem"), allow_null=True
    )
    detail = serializers.CharField()

    class Meta(OfferingMailData.Meta):
        fields = (
            *OfferingMailData.Meta.fields,
            "smtp_configured",
            "delivery_backend",
            "detail",
        )


def deliver(record: OfferingMail) -> tuple[int, list[str]]:
    """Try each recipient separately; return delivered count and failures."""
    delivered = 0
    failures: list[str] = []
    effective = get_effective_smtp_config()
    sender = effective.from_email or settings.DEFAULT_FROM_EMAIL
    conn = open_runtime_smtp_connection(effective, fail_silently=False)
    for recipient in record.recipients:
        try:
            sent = send_mail(
                record.subject,
                record.message,
                sender,
                [recipient],
                fail_silently=False,
                connection=conn,
            )
        except (OSError, smtplib.SMTPException) as error:
            failures.append(f"{recipient}: {str(error)[:MAX_ERROR]}")
        else:
            if sent:
                delivered += 1
            else:
                failures.append(f"{recipient}: backend não confirmou a entrega")
    if failures:
        record.status = OfferingMail.Status.FAILED
        record.error = (
            f"Entregues {delivered} de {len(record.recipients)}. " + "; ".join(failures)
        )[:4000]
        record.sent_at = None
    else:
        record.status = OfferingMail.Status.SENT
        record.error = ""
        record.sent_at = timezone.now()
    record.save(update_fields=("status", "error", "sent_at", "updated_at"))
    return delivered, failures


def response_data(record: OfferingMail, detail: str) -> dict:
    return {
        **OfferingMailData(record).data,
        "smtp_configured": smtp_configured(),
        "delivery_backend": delivery_backend(),
        "detail": detail,
    }


class TeachingMail(AcademicView):
    @extend_schema(responses=OfferingMailOutboxData)
    def get(self, request, pk):
        require_teacher(self.access(request, pk))
        get_object_or_404(LegacyOffering, pk=pk)
        items = OfferingMail.objects.filter(offering_id=pk).order_by(
            "-created_at", "-id"
        )[:MAX_OUTBOX_ITEMS]
        return Response(
            {
                "smtp_configured": smtp_configured(),
                "delivery_backend": delivery_backend(),
                "items": OfferingMailData(items, many=True).data,
            }
        )

    @extend_schema(request=OfferingMailInput, responses={201: OfferingMailResultData})
    def post(self, request, pk):
        access = self.access(request, pk)
        require_teacher(access)
        offering = get_object_or_404(
            LegacyOffering.objects.select_related("course"), pk=pk
        )
        form = OfferingMailInput(data=request.data)
        form.is_valid(raise_exception=True)
        recipients = class_recipients(pk)
        if not recipients:
            return Response(
                {
                    "detail": (
                        "Não há destinatários ativos com e-mail nesta turma. "
                        "Nada foi registrado."
                    )
                },
                status=400,
            )

        backend = delivery_backend()
        record = OfferingMail.objects.create(
            offering=offering,
            requested_by=access.email,
            subject=effective_subject(offering, form.validated_data["subject"]),
            message=form.validated_data["message"],
            recipients=recipients,
            delivery_backend=backend or "",
        )

        if backend is None:
            return Response(
                response_data(
                    record,
                    "SMTP não configurado: a mensagem foi registrada no outbox "
                    "como pendente e não foi enviada. A entrega externa não foi "
                    "validada.",
                ),
                status=201,
            )

        delivered, failures = deliver(record)
        if failures and delivered == 0:
            detail = (
                f"Falha ao enviar: {record.error}. "
                "O registro ficou como falha no outbox."
            )
        elif failures:
            detail = (
                f"Envio parcial: {delivered} de {len(recipients)} destinatário(s) "
                "receberam a mensagem; o registro ficou como falha no outbox."
            )
        else:
            detail = f"Mensagem enviada para {delivered} destinatário(s) via {backend}."
        return Response(response_data(record, detail), status=201)
