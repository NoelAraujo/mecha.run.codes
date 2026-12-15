"""Leitura administrativa da operação: estatísticas, auditoria e histórico de e-mails.

As tabelas `logs` e `mail_logs` continuam sob gestão do legado. Este módulo apenas
as consulta; não grava, não apaga e não reenvia e-mail. Em particular, o corpo da
mensagem e o hash de abertura nunca são devolvidos pela API, pois podem conter
links de uso único e credenciais.
"""

from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .administration import AdministrationView
from .models import (
    LegacyExercise,
    LegacyLog,
    LegacyMailLog,
    LegacyOffering,
    LegacySubmission,
    LegacyUser,
)

MAX_FILTER_LENGTH = 255
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100


class OperationPagination(PageNumberPagination):
    page_size = DEFAULT_PAGE_SIZE
    page_size_query_param = "page_size"
    max_page_size = MAX_PAGE_SIZE


def filter_term(request, name):
    """Trecho de busca opcional; recusa termos longos demais para a consulta."""
    value = request.query_params.get(name, "").strip()
    if len(value) > MAX_FILTER_LENGTH:
        raise ValidationError(
            {name: f"O filtro deve ter até {MAX_FILTER_LENGTH} caracteres."}
        )
    return value


class AuditLogData(serializers.ModelSerializer):
    class Meta:
        model = LegacyLog
        fields = ("id", "user_email", "datetime", "ip", "action")


class MailLogData(serializers.ModelSerializer):
    class Meta:
        model = LegacyMailLog
        # Sem `message` e sem `hash`: corpo e token de abertura ficam fora da API.
        fields = (
            "id",
            "sent_to",
            "subject",
            "sent_date",
            "opened",
            "first_opened_time",
        )


class AuditLogs(generics.ListAPIView):
    permission_classes = AdministrationView.permission_classes
    serializer_class = AuditLogData
    pagination_class = OperationPagination

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "user_email", OpenApiTypes.STR, description="Trecho do e-mail"
            ),
            OpenApiParameter("action", OpenApiTypes.STR, description="Trecho da ação"),
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        query = LegacyLog.objects.all()
        user_email = filter_term(self.request, "user_email")
        action = filter_term(self.request, "action")
        if user_email:
            query = query.filter(user_email__icontains=user_email)
        if action:
            query = query.filter(action__icontains=action)
        return query.order_by("-datetime", "-id")


class MailLogs(generics.ListAPIView):
    """Histórico somente leitura; a API não envia nem altera mensagens."""

    permission_classes = AdministrationView.permission_classes
    serializer_class = MailLogData
    pagination_class = OperationPagination

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "sent_to", OpenApiTypes.STR, description="Trecho do destinatário"
            ),
            OpenApiParameter(
                "opened",
                OpenApiTypes.STR,
                description="1 para abertos, 0 para não abertos; vazio para todos",
            ),
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        query = LegacyMailLog.objects.all()
        sent_to = filter_term(self.request, "sent_to")
        if sent_to:
            query = query.filter(sent_to__icontains=sent_to)
        opened = self.request.query_params.get("opened", "").strip()
        if opened not in ("", "0", "1"):
            raise ValidationError(
                {"opened": "Use 1 para abertos, 0 para não abertos ou omita o filtro."}
            )
        if opened == "1":
            query = query.filter(opened__gt=0)
        elif opened == "0":
            query = query.filter(Q(opened=0) | Q(opened__isnull=True))
        return query.order_by("-sent_date", "-id")


class RecentSubmissionData(serializers.ModelSerializer):
    exercise_title = serializers.CharField(source="exercise.title", read_only=True)
    offering_id = serializers.IntegerField(
        source="exercise.offering_id", read_only=True
    )

    class Meta:
        model = LegacySubmission
        fields = (
            "id",
            "user_email_id",
            "exercise_id",
            "exercise_title",
            "offering_id",
            "status",
            "score",
            "commit_time",
        )


class UserTypeCount(serializers.Serializer):
    type = serializers.IntegerField()
    count = serializers.IntegerField()


class UserStatistics(serializers.Serializer):
    total = serializers.IntegerField()
    confirmed = serializers.IntegerField()
    administrators = serializers.IntegerField()
    by_type = UserTypeCount(many=True)


class OfferingStatistics(serializers.Serializer):
    total = serializers.IntegerField()
    active = serializers.IntegerField()


class ExerciseStatistics(serializers.Serializer):
    total = serializers.IntegerField()
    open = serializers.IntegerField()
    archived = serializers.IntegerField()


class StatusCount(serializers.Serializer):
    status = serializers.IntegerField()
    count = serializers.IntegerField()


class SubmissionStatistics(serializers.Serializer):
    total = serializers.IntegerField()
    last_24h = serializers.IntegerField()
    last_7d = serializers.IntegerField()
    by_status = StatusCount(many=True)
    recent = RecentSubmissionData(many=True)


class CounterStatistics(serializers.Serializer):
    total = serializers.IntegerField()


class LogStatistics(CounterStatistics):
    last_24h = serializers.IntegerField()


class MailStatistics(CounterStatistics):
    opened = serializers.IntegerField()
    unopened = serializers.IntegerField()


class StatisticsData(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    users = UserStatistics()
    offerings = OfferingStatistics()
    exercises = ExerciseStatistics()
    submissions = SubmissionStatistics()
    logs = LogStatistics()
    mail = MailStatistics()


class AdministrationStatistics(AdministrationView):
    @extend_schema(responses=StatisticsData)
    def get(self, request):
        now = timezone.now()
        last_24h = now - timedelta(hours=24)
        last_7d = now - timedelta(days=7)

        users = LegacyUser.objects.all()
        submissions = LegacySubmission.objects.all()
        logs = LegacyLog.objects.all()
        mail = LegacyMailLog.objects.all()

        return Response(
            {
                "generated_at": now,
                "users": {
                    "total": users.count(),
                    "confirmed": users.filter(confirmed=True).count(),
                    "administrators": users.filter(confirmed=True, type__gte=3).count(),
                    "by_type": list(
                        users.values("type")
                        .annotate(count=Count("id"))
                        .order_by("type")
                    ),
                },
                "offerings": {
                    "total": LegacyOffering.objects.count(),
                    "active": LegacyOffering.objects.filter(
                        end_date__gte=timezone.localdate()
                    ).count(),
                },
                "exercises": {
                    "total": LegacyExercise.objects.count(),
                    "open": LegacyExercise.objects.filter(deadline__gte=now)
                    .filter(Q(open_date__isnull=True) | Q(open_date__lte=now))
                    .exclude(removed=True)
                    .exclude(ghost=True)
                    .count(),
                    "archived": LegacyExercise.objects.filter(removed=True).count(),
                },
                "submissions": {
                    "total": submissions.count(),
                    "last_24h": submissions.filter(commit_time__gte=last_24h).count(),
                    "last_7d": submissions.filter(commit_time__gte=last_7d).count(),
                    "by_status": list(
                        submissions.values("status")
                        .annotate(count=Count("id"))
                        .order_by("status")
                    ),
                    "recent": RecentSubmissionData(
                        submissions.select_related("exercise", "user").order_by(
                            "-commit_time", "-id"
                        )[:20],
                        many=True,
                    ).data,
                },
                "logs": {
                    "total": logs.count(),
                    "last_24h": logs.filter(datetime__gte=last_24h).count(),
                },
                "mail": {
                    "total": mail.count(),
                    "opened": mail.filter(opened__gt=0).count(),
                    "unopened": mail.filter(
                        Q(opened=0) | Q(opened__isnull=True)
                    ).count(),
                },
            }
        )
