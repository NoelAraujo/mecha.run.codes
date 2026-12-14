from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .academic import AcademicView, OfferingData
from .models import LegacyEnrollment, LegacyOffering


class EnrollmentCodeInput(serializers.Serializer):
    code = serializers.CharField(
        max_length=10,
        trim_whitespace=True,
        error_messages={
            "required": "Informe o código de matrícula.",
            "blank": "Informe o código de matrícula.",
            "max_length": "O código de matrícula deve ter até 10 caracteres.",
        },
    )

    def validate_code(self, value):
        if not value:
            raise ValidationError("Informe o código de matrícula.")
        return value


class EnrollmentByCode(AcademicView):
    """Matrícula do aluno pelo código divulgado pelo professor da turma."""

    @extend_schema(
        request=EnrollmentCodeInput, responses={200: OfferingData, 201: OfferingData}
    )
    def post(self, request):
        form = EnrollmentCodeInput(data=request.data)
        form.is_valid(raise_exception=True)
        code = form.validated_data["code"]
        account = self.account(request)
        with transaction.atomic():
            # The lock serializes the seat count and the idempotent creation for
            # the same class, including two simultaneous submissions by a student.
            offering = (
                LegacyOffering.objects.select_for_update()
                .filter(enrollment_code__iexact=code, visible_to_enroll=True)
                .order_by("id")
                .first()
            )
            if offering is None:
                raise ValidationError(
                    {
                        "detail": (
                            "Código de matrícula inválido ou turma fechada "
                            "para matrícula."
                        )
                    }
                )
            membership = LegacyEnrollment.objects.filter(
                offering=offering, user_email=account
            ).first()
            if membership is not None:
                if membership.banned:
                    raise PermissionDenied("Você está bloqueado nesta turma.")
                # Repeating the same code keeps the current role and does not
                # create a second enrollment.
                return Response(OfferingData(offering).data)
            students = LegacyEnrollment.objects.filter(
                offering=offering, role=0, banned=False
            ).count()
            if (
                offering.max_students is not None
                and offering.max_students > 0
                and students >= offering.max_students
            ):
                raise ValidationError({"detail": "A turma atingiu o limite de alunos."})
            LegacyEnrollment.objects.create(
                offering=offering, user_email=account, role=0, banned=False
            )
        return Response(OfferingData(offering).data, status=201)
