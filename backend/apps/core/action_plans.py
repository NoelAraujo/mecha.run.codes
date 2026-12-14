"""Planos de publicação/impacto com revisão e aprovação de uso único na web."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .academic import AcademicView
from .exercise_lists import ExerciseListData, prefetched
from .models import ActionPlan, ExerciseList, ExerciseListItem, LegacyExercise
from .teaching import require_teacher

ACTION_PLAN_TTL_MINUTES = 60


def plan_approval_url(plan_id) -> str:
    scheme = "https" if settings.RUNCODES_PUBLIC_HTTPS else "http"
    return f"{scheme}://{settings.RUNCODES_PUBLIC_HOST}/#/planos/{plan_id}"


class ActionPlanData(serializers.ModelSerializer):
    approval_url = serializers.SerializerMethodField()

    class Meta:
        model = ActionPlan
        fields = (
            "id",
            "kind",
            "offering_id",
            "target_id",
            "payload",
            "summary",
            "expected_revision",
            "created_by",
            "created_at",
            "expires_at",
            "approved_by",
            "executed_at",
            "status",
            "approval_url",
        )

    def get_approval_url(self, plan: ActionPlan) -> str:
        return plan_approval_url(plan.pk)


class PublishPlanCreateInput(serializers.Serializer):
    expected_revision = serializers.IntegerField(min_value=1, required=False)


class ExerciseListPublishPlanCreate(AcademicView):
    """Prepara um plano de publicação de lista para aprovação explícita pelo professor."""

    @extend_schema(request=PublishPlanCreateInput, responses={201: ActionPlanData})
    def post(self, request, pk):
        form = PublishPlanCreateInput(data=request.data or {})
        form.is_valid(raise_exception=True)
        exercise_list = get_object_or_404(ExerciseList, pk=pk)
        access = self.access(request, exercise_list.offering_id)
        require_teacher(access)
        if exercise_list.state != ExerciseList.State.DRAFT:
            return Response(
                {"detail": "Esta lista já foi publicada."},
                status=status.HTTP_409_CONFLICT,
            )
        expected = form.validated_data.get("expected_revision", exercise_list.revision)
        if expected != exercise_list.revision:
            return Response(
                {
                    "detail": (
                        "A lista mudou desde a última leitura. "
                        "Recarregue antes de preparar a publicação."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
        items = list(
            ExerciseListItem.objects.filter(exercise_list=exercise_list)
            .select_related("exercise")
            .order_by("position", "id")
        )
        if not items:
            raise ValidationError(
                "Adicione ao menos um exercício antes de preparar a publicação."
            )
        summary = {
            "title": exercise_list.title,
            "open_date": exercise_list.open_date.isoformat(),
            "deadline": exercise_list.deadline.isoformat(),
            "item_count": len(items),
            "items": [
                {
                    "exercise_id": item.exercise_id,
                    "title": item.exercise.title,
                    "position": item.position,
                }
                for item in items
            ],
        }
        plan = ActionPlan.objects.create(
            kind=ActionPlan.Kind.PUBLISH_LIST,
            offering_id=exercise_list.offering_id,
            target_id=exercise_list.pk,
            payload={"exercise_list_id": exercise_list.pk},
            summary=summary,
            expected_revision=exercise_list.revision,
            created_by=access.email,
            expires_at=timezone.now() + timedelta(minutes=ACTION_PLAN_TTL_MINUTES),
        )
        return Response(ActionPlanData(plan).data, status=status.HTTP_201_CREATED)


class ActionPlanDetail(AcademicView):
    """Consulta os detalhes e o estado atual de um plano de aprovação."""

    @extend_schema(responses=ActionPlanData)
    def get(self, request, pk):
        plan = get_object_or_404(ActionPlan, pk=pk)
        access = self.access(request, plan.offering_id)
        if not access.can_manage_offering():
            raise Http404
        if (
            plan.status == ActionPlan.Status.PENDING
            and plan.expires_at <= timezone.now()
        ):
            plan.status = ActionPlan.Status.EXPIRED
            plan.save(update_fields=("status",))
        return Response(ActionPlanData(plan).data)


class ActionPlanApproveResult(serializers.Serializer):
    plan = ActionPlanData()
    result = serializers.DictField()


class ActionPlanApprove(AcademicView):
    """Aprova e executa um plano pendente de forma atômica e de uso único."""

    @extend_schema(request=None, responses=ActionPlanApproveResult)
    def post(self, request, pk):
        now = timezone.now()
        with transaction.atomic():
            plan = get_object_or_404(ActionPlan.objects.select_for_update(), pk=pk)
            access = self.access(request, plan.offering_id)
            require_teacher(access)

            if plan.status != ActionPlan.Status.PENDING:
                return Response(
                    {
                        "detail": f"Este plano não está mais pendente (estado: {plan.status})."
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            if plan.expires_at <= now:
                plan.status = ActionPlan.Status.EXPIRED
                plan.save(update_fields=("status",))
                return Response(
                    {"detail": "Este plano expirou. Prepare um novo plano."},
                    status=status.HTTP_409_CONFLICT,
                )
            if plan.kind != ActionPlan.Kind.PUBLISH_LIST:
                raise ValidationError("Tipo de plano não suportado.")

            exercise_list = get_object_or_404(
                ExerciseList.objects.select_for_update(), pk=plan.target_id
            )
            if exercise_list.state != ExerciseList.State.DRAFT or (
                plan.expected_revision is not None
                and exercise_list.revision != plan.expected_revision
            ):
                plan.status = ActionPlan.Status.INVALIDATED
                plan.save(update_fields=("status",))
                return Response(
                    {
                        "detail": (
                            "A lista foi alterada ou publicada depois que o plano foi criado. "
                            "O plano foi invalidado."
                        )
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            items = list(
                ExerciseListItem.objects.filter(exercise_list=exercise_list)
                .select_related("exercise")
                .order_by("position", "id")
            )
            if not items:
                plan.status = ActionPlan.Status.INVALIDATED
                plan.save(update_fields=("status",))
                return Response(
                    {"detail": "A lista não tem exercícios para publicar."},
                    status=status.HTTP_409_CONFLICT,
                )
            ids = [item.exercise_id for item in items]
            exercises = {
                exercise.pk: exercise
                for exercise in LegacyExercise.objects.select_for_update()
                .filter(pk__in=ids)
                .order_by("pk")
            }
            for item in items:
                exercise = exercises.get(item.exercise_id)
                if (
                    exercise is None
                    or exercise.offering_id != exercise_list.offering_id
                    or exercise.removed
                    or exercise.ghost
                ):
                    plan.status = ActionPlan.Status.INVALIDATED
                    plan.save(update_fields=("status",))
                    return Response(
                        {
                            "detail": (
                                f"O exercício {item.exercise_id} não pode mais ser publicado; "
                                "o plano foi invalidado."
                            )
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

            for exercise in exercises.values():
                exercise.open_date = exercise_list.open_date
                exercise.deadline = exercise_list.deadline
                exercise.save(update_fields=("open_date", "deadline"))
            exercise_list.state = ExerciseList.State.PUBLISHED
            exercise_list.published_at = now
            exercise_list.revision += 1
            exercise_list.save(
                update_fields=("state", "published_at", "revision", "updated_at")
            )

            plan.status = ActionPlan.Status.EXECUTED
            plan.approved_by = access.email
            plan.executed_at = now
            plan.save(update_fields=("status", "approved_by", "executed_at"))
            result = ExerciseListData(prefetched(exercise_list)).data
        return Response({"plan": ActionPlanData(plan).data, "result": result})
