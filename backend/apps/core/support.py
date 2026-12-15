"""FAQ, support tickets and notices over the legacy tables.

The tables ``questions``, ``tickets`` and ``alerts`` are owned by the legacy
schema and are read/written through ``managed = False`` models. The legacy
``tickets`` table has a single ``message`` column and no reply thread, so an
administrator reply updates that message.
"""

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .access import IsInstitutionAdmin, is_admin_account, visible_alerts
from .models import (
    LegacyAlert,
    LegacyOffering,
    LegacyQuestion,
    LegacyTicket,
    LegacyUser,
)

TICKET_TYPES = ((0, "Bug"), (1, "Problema"), (2, "Sugestão"), (3, "Pedido"))
TICKET_STATUSES = ((0, "Aberto"), (1, "Fechado"))
TICKET_PRIORITIES = (
    (0, "Muito alta"),
    (1, "Alta"),
    (2, "Normal"),
    (3, "Baixa"),
    (4, "Muito baixa"),
)
ALERT_TYPES = (
    (0, "Aviso (amarelo)"),
    (1, "Perigo (vermelho)"),
    (2, "Informação (azul)"),
    (3, "Sucesso (verde)"),
)
ALERT_RECIPIENTS = ((0, "Alunos"), (1, "Monitores"), (2, "Professores"))

FAQ_SEARCH_LIMIT = 350
SUPPORT_LIST_LIMIT = 500


def support_account(request):
    """Return the confirmed legacy account behind the Django session."""
    return get_object_or_404(
        LegacyUser.objects.only("email", "type", "confirmed"),
        email=request.user.get_username(),
        confirmed=True,
    )


def _name(choices, value):
    return dict(choices).get(value, str(value))


class QuestionData(serializers.ModelSerializer):
    title = serializers.CharField(max_length=350)
    text = serializers.CharField(allow_blank=False)
    tags = serializers.CharField(max_length=350, allow_blank=True)

    class Meta:
        model = LegacyQuestion
        fields = ("id", "title", "text", "tags")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for field in ("title", "text", "tags"):
            data[field] = data[field] or ""
        return data


class QuestionListCreate(APIView):
    @extend_schema(
        auth=[],
        parameters=[
            OpenApiParameter(
                "search", OpenApiTypes.STR, description="Título, texto ou tags"
            )
        ],
        responses=QuestionData(many=True),
    )
    def get(self, request):
        search = request.query_params.get("search", "").strip()
        if len(search) > FAQ_SEARCH_LIMIT:
            raise ValidationError(
                f"A busca deve ter até {FAQ_SEARCH_LIMIT} caracteres."
            )
        questions = LegacyQuestion.objects.all()
        if search:
            questions = (
                questions.filter(title__icontains=search)
                | questions.filter(text__icontains=search)
                | questions.filter(tags__icontains=search)
            )
        return Response(
            QuestionData(questions.order_by("-id")[:SUPPORT_LIST_LIMIT], many=True).data
        )

    @extend_schema(request=QuestionData, responses={201: QuestionData})
    def post(self, request):
        data = QuestionData(data=request.data)
        data.is_valid(raise_exception=True)
        question = data.save()
        return Response(QuestionData(question).data, status=201)

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return ()
        return (IsAuthenticated(), IsInstitutionAdmin())


class QuestionDetail(APIView):
    def get_object(self, pk):
        return get_object_or_404(LegacyQuestion, pk=pk)

    @extend_schema(auth=[], responses=QuestionData)
    def get(self, request, pk):
        return Response(QuestionData(self.get_object(pk)).data)

    @extend_schema(request=QuestionData, responses=QuestionData)
    def put(self, request, pk):
        return self._save(request, pk, partial=False)

    @extend_schema(request=QuestionData, responses=QuestionData)
    def patch(self, request, pk):
        return self._save(request, pk, partial=True)

    def _save(self, request, pk, partial):
        data = QuestionData(self.get_object(pk), data=request.data, partial=partial)
        data.is_valid(raise_exception=True)
        data.save()
        return Response(data.data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        self.get_object(pk).delete()
        return Response(status=204)

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return ()
        return (IsAuthenticated(), IsInstitutionAdmin())


class TicketCreateData(serializers.ModelSerializer):
    type = serializers.ChoiceField(choices=TICKET_TYPES)
    priority = serializers.ChoiceField(choices=TICKET_PRIORITIES, default=2)
    message = serializers.CharField(allow_blank=False)

    class Meta:
        model = LegacyTicket
        fields = ("type", "priority", "message")


class TicketUpdateData(serializers.ModelSerializer):
    type = serializers.ChoiceField(choices=TICKET_TYPES, required=False)
    status = serializers.ChoiceField(choices=TICKET_STATUSES, required=False)
    solved = serializers.BooleanField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=TICKET_PRIORITIES, required=False)
    message = serializers.CharField(allow_blank=False, required=False)

    class Meta:
        model = LegacyTicket
        fields = ("type", "status", "solved", "priority", "message")

    def update(self, instance, validated_data):
        # The legacy ``datetime`` column has no time zone; rewrite only the
        # fields sent by the administrator to avoid touching the timestamp.
        if not validated_data:
            return instance
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=validated_data.keys())
        return instance


class TicketData(serializers.ModelSerializer):
    users_email = serializers.CharField(source="users_email_id", read_only=True)
    type_name = serializers.SerializerMethodField()
    status_name = serializers.SerializerMethodField()
    priority_name = serializers.SerializerMethodField()

    class Meta:
        model = LegacyTicket
        fields = (
            "id",
            "users_email",
            "datetime",
            "type",
            "type_name",
            "status",
            "status_name",
            "solved",
            "priority",
            "priority_name",
            "message",
        )
        read_only_fields = fields

    def get_type_name(self, ticket) -> str:
        return _name(TICKET_TYPES, ticket.type)

    def get_status_name(self, ticket) -> str:
        return _name(TICKET_STATUSES, ticket.status)

    def get_priority_name(self, ticket) -> str:
        return _name(TICKET_PRIORITIES, ticket.priority)


class TicketListCreate(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=TicketData(many=True))
    def get(self, request):
        account = support_account(request)
        tickets = LegacyTicket.objects.select_related("user")
        if not is_admin_account(account):
            tickets = tickets.filter(user_id=account.id)
        tickets = tickets.order_by("status", "priority", "-datetime")
        return Response(TicketData(tickets[:SUPPORT_LIST_LIMIT], many=True).data)

    @extend_schema(request=TicketCreateData, responses={201: TicketData})
    def post(self, request):
        account = support_account(request)
        data = TicketCreateData(data=request.data)
        data.is_valid(raise_exception=True)
        ticket = LegacyTicket.objects.create(
            user=account,
            datetime=timezone.now(),
            status=0,
            solved=False,
            **data.validated_data,
        )
        return Response(TicketData(ticket).data, status=201)


class TicketDetail(APIView):
    permission_classes = (IsAuthenticated,)

    def get_object(self, request, pk):
        account = support_account(request)
        ticket = get_object_or_404(
            LegacyTicket.objects.select_related("user"), pk=pk
        )
        admin = is_admin_account(account)
        if not admin and ticket.user_id != account.id:
            # Do not disclose tickets owned by another student.
            raise Http404
        return ticket, admin

    @extend_schema(responses=TicketData)
    def get(self, request, pk):
        ticket, _ = self.get_object(request, pk)
        return Response(TicketData(ticket).data)

    @extend_schema(request=TicketUpdateData, responses=TicketData)
    def patch(self, request, pk):
        ticket, admin = self.get_object(request, pk)
        if not admin:
            raise PermissionDenied
        data = TicketUpdateData(ticket, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        data.save()
        return Response(TicketData(ticket).data)


class TicketClose(APIView):
    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(request=None, responses=TicketData)
    def post(self, request, pk):
        ticket = get_object_or_404(LegacyTicket, pk=pk)
        ticket.status = 1
        ticket.save(update_fields=["status"])
        return Response(TicketData(ticket).data)


class TicketSolve(APIView):
    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(request=None, responses=TicketData)
    def post(self, request, pk):
        ticket = get_object_or_404(LegacyTicket, pk=pk)
        ticket.solved = True
        ticket.save(update_fields=["solved"])
        return Response(TicketData(ticket).data)


class AlertData(serializers.ModelSerializer):
    user_email = serializers.CharField(source="user_email_id", read_only=True)
    offering_id = serializers.PrimaryKeyRelatedField(
        source="offering",
        queryset=LegacyOffering.objects.all(),
        allow_null=True,
        required=False,
    )
    type = serializers.ChoiceField(choices=ALERT_TYPES)
    recipients = serializers.ChoiceField(choices=ALERT_RECIPIENTS)
    title = serializers.CharField(max_length=100)
    message = serializers.CharField(max_length=255)
    valid = serializers.DateField()

    class Meta:
        model = LegacyAlert
        fields = (
            "id",
            "type",
            "offering_id",
            "recipients",
            "user_email",
            "valid",
            "title",
            "message",
        )
        read_only_fields = ("id", "user_email")


class AlertListCreate(APIView):
    @extend_schema(responses=AlertData(many=True))
    def get(self, request):
        account = support_account(request)
        alerts = (
            visible_alerts(account).select_related("user").order_by("-valid", "-id")
        )
        return Response(AlertData(alerts[:SUPPORT_LIST_LIMIT], many=True).data)

    @extend_schema(request=AlertData, responses={201: AlertData})
    def post(self, request):
        account = support_account(request)
        data = AlertData(data=request.data)
        data.is_valid(raise_exception=True)
        alert = data.save(user=account)
        return Response(AlertData(alert).data, status=201)

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return (IsAuthenticated(),)
        return (IsAuthenticated(), IsInstitutionAdmin())


class AlertDetail(APIView):
    def get_object(self, request, pk):
        account = support_account(request)
        return get_object_or_404(visible_alerts(account), pk=pk)

    @extend_schema(responses=AlertData)
    def get(self, request, pk):
        return Response(AlertData(self.get_object(request, pk)).data)

    @extend_schema(request=AlertData, responses=AlertData)
    def put(self, request, pk):
        return self._save(request, pk, partial=False)

    @extend_schema(request=AlertData, responses=AlertData)
    def patch(self, request, pk):
        return self._save(request, pk, partial=True)

    def _save(self, request, pk, partial):
        data = AlertData(
            self.get_object(request, pk), data=request.data, partial=partial
        )
        data.is_valid(raise_exception=True)
        data.save()
        return Response(data.data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        self.get_object(request, pk).delete()
        return Response(status=204)

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return (IsAuthenticated(),)
        return (IsAuthenticated(), IsInstitutionAdmin())
