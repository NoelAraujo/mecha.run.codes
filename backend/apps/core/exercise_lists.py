"""Listas de exercícios com abertura e prazo comuns.

O legado tem uma data por exercício. A lista guarda o plano em rascunho e, ao
ser publicada, copia as datas para os exercícios participantes em uma única
transação, sem tocar nos exercícios que não pertencem a ela. Cada exercício
participa de no máximo uma lista, porque duas listas publicadas com prazos
diferentes disputariam as mesmas colunas do legado.
"""

from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from .academic import AcademicView
from .models import ExerciseList, ExerciseListItem, LegacyExercise, LegacyOffering
from .teaching import require_teacher

MAX_ITEMS = 500


class ExerciseListConflict(APIException):
    """Recusa uma gravação sobre uma versão que o cliente não leu."""

    status_code = 409
    default_detail = (
        "A lista foi alterada por outra sessão. Recarregue e tente novamente."
    )


def aware(value):
    """Normaliza datas; o legado e os formulários enviam horários sem fuso."""
    if value is not None and timezone.is_naive(value):
        return timezone.make_aware(value, timezone.get_default_timezone())
    return value


def check_revision(exercise_list, expected):
    if expected is not None and expected != exercise_list.revision:
        raise ExerciseListConflict()


def bump_revision(exercise_list):
    exercise_list.revision += 1
    exercise_list.save(update_fields=("revision", "updated_at"))


class ExerciseListItemData(serializers.ModelSerializer):
    exercise_id = serializers.IntegerField(read_only=True)
    title = serializers.CharField(source="exercise.title", read_only=True)
    archived = serializers.SerializerMethodField()

    class Meta:
        model = ExerciseListItem
        fields = ("exercise_id", "title", "position", "archived")

    @extend_schema_field(bool)
    def get_archived(self, item):
        return bool(item.exercise.removed)


class ExerciseListData(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = ExerciseList
        fields = (
            "id",
            "offering_id",
            "title",
            "description",
            "open_date",
            "deadline",
            "state",
            "revision",
            "published_at",
            "items",
            "item_count",
        )

    @extend_schema_field(ExerciseListItemData(many=True))
    def get_items(self, exercise_list):
        return ExerciseListItemData(exercise_list.items.all(), many=True).data

    @extend_schema_field(int)
    def get_item_count(self, exercise_list):
        return len(exercise_list.items.all())


class ExerciseListInput(serializers.ModelSerializer):
    description = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = ExerciseList
        fields = ("title", "description", "open_date", "deadline")

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise ValidationError("Informe um título.")
        return value

    def validate(self, attrs):
        for field in ("open_date", "deadline"):
            if field in attrs:
                attrs[field] = aware(attrs[field])
        opening = attrs.get("open_date", getattr(self.instance, "open_date", None))
        deadline = attrs.get("deadline", getattr(self.instance, "deadline", None))
        if opening is None or deadline is None or opening >= deadline:
            raise ValidationError("A abertura deve anteceder o prazo.")
        return attrs


class ExerciseListUpdateInput(ExerciseListInput):
    expected_revision = serializers.IntegerField(required=False, min_value=1)

    class Meta(ExerciseListInput.Meta):
        fields = (*ExerciseListInput.Meta.fields, "expected_revision")


class PublishInput(serializers.Serializer):
    expected_revision = serializers.IntegerField(required=False, min_value=1)


class AddItemInput(serializers.Serializer):
    exercise_id = serializers.IntegerField(min_value=1)
    expected_revision = serializers.IntegerField(required=False, min_value=1)


class ItemsInput(serializers.Serializer):
    exercise_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
        max_length=MAX_ITEMS,
    )
    expected_revision = serializers.IntegerField(required=False, min_value=1)

    def validate_exercise_ids(self, ids):
        if len(ids) != len(set(ids)):
            raise ValidationError(
                "O mesmo exercício não pode aparecer duas vezes na lista."
            )
        return ids


def expected_from_query(request):
    raw = request.query_params.get("expected_revision")
    if raw in (None, ""):
        return None
    try:
        value = int(raw)
    except ValueError as error:
        raise ValidationError(
            {"expected_revision": "Informe um número inteiro."}
        ) from error
    if value < 1:
        raise ValidationError({"expected_revision": "A versão deve ser positiva."})
    return value


def prefetched(exercise_list):
    return (
        ExerciseList.objects.prefetch_related("items__exercise")
        .select_related("offering")
        .get(pk=exercise_list.pk)
    )


def visible_list(request, view, pk):
    exercise_list = get_object_or_404(
        ExerciseList.objects.select_related("offering"), pk=pk
    )
    access = view.access(request, exercise_list.offering_id)
    if not access.can_read_offering():
        raise Http404
    if exercise_list.state != ExerciseList.State.PUBLISHED and not (
        access.is_admin or access.role == 2
    ):
        raise Http404
    return exercise_list, access


def locked_draft(request, view, pk):
    exercise_list = get_object_or_404(ExerciseList.objects.select_for_update(), pk=pk)
    access = view.access(request, exercise_list.offering_id)
    require_teacher(access)
    if exercise_list.state != ExerciseList.State.DRAFT:
        raise ExerciseListConflict(
            "Uma lista publicada não pode ser alterada. Crie uma nova lista."
        )
    return exercise_list


def checked_exercises(exercise_list, ids):
    """Valida existência, turma e exclusividade dos exercícios escolhidos."""
    exercises = list(
        LegacyExercise.objects.filter(pk__in=ids, removed=False, ghost=False)
    )
    found = {exercise.pk: exercise for exercise in exercises}
    missing = next((item for item in ids if item not in found), None)
    if missing is not None:
        raise ValidationError(
            {
                "exercise_ids": (
                    f"O exercício {missing} não existe, está arquivado ou não "
                    "pode participar de uma lista."
                )
            }
        )
    for exercise in exercises:
        if exercise.offering_id != exercise_list.offering_id:
            raise ValidationError(
                {"exercise_ids": (f"O exercício {exercise.pk} pertence a outra turma.")}
            )
    conflict = (
        ExerciseListItem.objects.filter(exercise_id__in=ids)
        .exclude(exercise_list=exercise_list)
        .select_related("exercise")
        .first()
    )
    if conflict is not None:
        raise ValidationError(
            {
                "exercise_ids": (
                    f"O exercício {conflict.exercise_id} já pertence a outra "
                    "lista desta turma."
                )
            }
        )
    return exercises


def write_positions(exercise_list, ids):
    """Substitui a composição e a ordem da lista pela sequência informada."""
    checked_exercises(exercise_list, ids)
    ExerciseListItem.objects.filter(exercise_list=exercise_list).exclude(
        exercise_id__in=ids
    ).delete()
    current = {
        item.exercise_id: item
        for item in ExerciseListItem.objects.filter(exercise_list=exercise_list)
    }
    for position, exercise_id in enumerate(ids, start=1):
        item = current.get(exercise_id)
        if item is None:
            ExerciseListItem.objects.create(
                exercise_list=exercise_list,
                exercise_id=exercise_id,
                position=position,
            )
        elif item.position != position:
            item.position = position
            item.save(update_fields=("position",))


class OfferingExerciseLists(AcademicView):
    @extend_schema(responses=ExerciseListData(many=True))
    def get(self, request, pk):
        access = self.access(request, pk)
        if not access.can_read_offering():
            raise Http404
        lists = ExerciseList.objects.filter(offering_id=pk).prefetch_related(
            "items__exercise"
        )
        if not (access.is_admin or access.role == 2):
            lists = lists.filter(state=ExerciseList.State.PUBLISHED)
        return Response(ExerciseListData(lists.order_by("-id"), many=True).data)

    @extend_schema(request=ExerciseListInput, responses={201: ExerciseListData})
    def post(self, request, pk):
        access = self.access(request, pk)
        require_teacher(access)
        get_object_or_404(LegacyOffering, pk=pk)
        data = ExerciseListInput(data=request.data)
        data.is_valid(raise_exception=True)
        exercise_list = data.save(offering_id=pk, created_by=access.email)
        return Response(ExerciseListData(prefetched(exercise_list)).data, status=201)


class ExerciseListDetail(AcademicView):
    @extend_schema(responses=ExerciseListData)
    def get(self, request, pk):
        exercise_list, _ = visible_list(request, self, pk)
        return Response(ExerciseListData(prefetched(exercise_list)).data)

    @extend_schema(request=ExerciseListUpdateInput, responses=ExerciseListData)
    def patch(self, request, pk):
        try:
            with transaction.atomic():
                exercise_list = locked_draft(request, self, pk)
                data = ExerciseListUpdateInput(
                    exercise_list, data=request.data, partial=True
                )
                data.is_valid(raise_exception=True)
                expected = data.validated_data.pop("expected_revision", None)
                check_revision(exercise_list, expected)
                exercise_list = data.save(revision=exercise_list.revision + 1)
                response = ExerciseListData(prefetched(exercise_list)).data
        except IntegrityError as error:
            raise ValidationError(
                "Não foi possível salvar a lista; verifique as datas."
            ) from error
        return Response(response)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        with transaction.atomic():
            exercise_list = get_object_or_404(
                ExerciseList.objects.select_for_update(), pk=pk
            )
            access = self.access(request, exercise_list.offering_id)
            require_teacher(access)
            check_revision(exercise_list, expected_from_query(request))
            exercise_list.delete()
        return Response(status=204)


class ExerciseListItems(AcademicView):
    @extend_schema(request=AddItemInput, responses=ExerciseListData)
    def post(self, request, pk):
        data = AddItemInput(data=request.data)
        data.is_valid(raise_exception=True)
        expected = data.validated_data.pop("expected_revision", None)
        try:
            with transaction.atomic():
                exercise_list = locked_draft(request, self, pk)
                check_revision(exercise_list, expected)
                exercise_id = data.validated_data["exercise_id"]
                checked_exercises(exercise_list, [exercise_id])
                last = (
                    ExerciseListItem.objects.filter(exercise_list=exercise_list)
                    .order_by("-position")
                    .first()
                )
                ExerciseListItem.objects.create(
                    exercise_list=exercise_list,
                    exercise_id=exercise_id,
                    position=(last.position if last else 0) + 1,
                )
                bump_revision(exercise_list)
                response = ExerciseListData(prefetched(exercise_list)).data
        except IntegrityError as error:
            raise ValidationError(
                "O exercício já está em uma lista desta turma."
            ) from error
        return Response(response)

    @extend_schema(request=ItemsInput, responses=ExerciseListData)
    def put(self, request, pk):
        data = ItemsInput(data=request.data)
        data.is_valid(raise_exception=True)
        expected = data.validated_data.pop("expected_revision", None)
        ids = data.validated_data["exercise_ids"]
        try:
            with transaction.atomic():
                exercise_list = locked_draft(request, self, pk)
                check_revision(exercise_list, expected)
                write_positions(exercise_list, ids)
                bump_revision(exercise_list)
                response = ExerciseListData(prefetched(exercise_list)).data
        except IntegrityError as error:
            raise ValidationError(
                "A lista mudou durante a gravação. Recarregue e tente novamente."
            ) from error
        return Response(response)


class ExerciseListItemDetail(AcademicView):
    @extend_schema(responses=ExerciseListData)
    def delete(self, request, pk, exercise_id):
        with transaction.atomic():
            exercise_list = locked_draft(request, self, pk)
            check_revision(exercise_list, expected_from_query(request))
            item = get_object_or_404(
                ExerciseListItem.objects.select_for_update(),
                exercise_list=exercise_list,
                exercise_id=exercise_id,
            )
            item.delete()
            remaining = ExerciseListItem.objects.filter(
                exercise_list=exercise_list
            ).order_by("position", "id")
            for position, other in enumerate(remaining, start=1):
                if other.position != position:
                    other.position = position
                    other.save(update_fields=("position",))
            bump_revision(exercise_list)
            response = ExerciseListData(prefetched(exercise_list)).data
        return Response(response)


class ExerciseListPublish(AcademicView):
    @extend_schema(request=PublishInput, responses=ExerciseListData)
    def post(self, request, pk):
        data = PublishInput(data=request.data or {})
        data.is_valid(raise_exception=True)
        expected = data.validated_data.get("expected_revision")
        with transaction.atomic():
            exercise_list = get_object_or_404(
                ExerciseList.objects.select_for_update(), pk=pk
            )
            access = self.access(request, exercise_list.offering_id)
            require_teacher(access)
            check_revision(exercise_list, expected)
            if exercise_list.state != ExerciseList.State.DRAFT:
                raise ExerciseListConflict("Esta lista já foi publicada.")
            items = list(
                ExerciseListItem.objects.filter(exercise_list=exercise_list)
                .select_related("exercise")
                .order_by("position", "id")
            )
            if not items:
                raise ValidationError(
                    "Adicione ao menos um exercício antes de publicar."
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
                    raise ValidationError(
                        "Remova o exercício "
                        f"{item.exercise_id} da lista antes de publicar."
                    )
            for exercise in exercises.values():
                exercise.open_date = exercise_list.open_date
                exercise.deadline = exercise_list.deadline
                exercise.save(update_fields=("open_date", "deadline"))
            exercise_list.state = ExerciseList.State.PUBLISHED
            exercise_list.published_at = timezone.now()
            exercise_list.revision += 1
            exercise_list.save(
                update_fields=(
                    "state",
                    "published_at",
                    "revision",
                    "updated_at",
                )
            )
            response = ExerciseListData(prefetched(exercise_list)).data
        return Response(response)
