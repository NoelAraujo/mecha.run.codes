"""Estatísticas históricas de entregas, notas e conclusão por turma/exercício.

A leitura é restrita a professor da turma ou administrador. Todas as séries e
agregações são calculadas no PostgreSQL (incluindo mediana via
``percentile_cont``); nenhuma listagem de entregas é carregada em memória.

Limites explícitos mantêm a resposta previsível: no máximo 366 dias por janela,
100 exercícios, 100 turmas e 50 períodos. A janela padrão é de 90 dias.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db.models import (
    Avg,
    Case,
    Count,
    F,
    FloatField,
    IntegerField,
    Max,
    Min,
    Q,
    Value,
    When,
)
from django.db.models.aggregates import Aggregate
from django.db.models.functions import Extract, TruncDate, TruncWeek
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .academic import AcademicView
from .access import OfferingAccess
from .administration import AdministrationView
from .models import (
    LegacyEnrollment,
    LegacyExercise,
    LegacyOffering,
    LegacySubmission,
    LegacyUser,
)

DEFAULT_RANGE_DAYS = 90
MAX_RANGE_DAYS = 366
MAX_EXERCISES = 100
MAX_OFFERINGS = 100
MAX_PERIODS = 50
APPROVAL_SCORE = 5
BUCKETS = ("day", "week")

# Status legado de `commits`. 4/5/6/9 já têm nota publicada; 0/1/2/3/7/10/11
# ainda estão na fila, executando ou aguardando ação humana.
STATUS_LABELS = {
    0: "Na fila",
    1: "Compilando",
    2: "Executando",
    3: "Executando",
    4: "Corrigida",
    5: "Concluída",
    6: "Erro de execução",
    7: "Aguardando nota manual",
    9: "Erro do corretor",
    10: "Executando",
    11: "Na fila",
}
FINAL_STATUSES = (4, 5, 6, 9)
GRADED = Q(status__in=FINAL_STATUSES, score__isnull=False)
COMPLETED = Q(status__in=FINAL_STATUSES, score__gte=APPROVAL_SCORE)


class Median(Aggregate):
    """Mediana calculada no servidor, inclusive em agregações por grupo."""

    function = "percentile_cont"
    template = "%(function)s(0.5) WITHIN GROUP (ORDER BY %(expressions)s)"
    output_field = FloatField()


def number(value, digits=2):
    if value is None:
        return None
    return round(float(value), digits)


def rate(part, whole):
    if not whole:
        return None
    return round(part / whole, 4)


@dataclass(frozen=True)
class HistoryFilters:
    offering: LegacyOffering | None
    exercise: LegacyExercise | None
    start: date
    end: date
    bucket: str

    @property
    def start_at(self):
        return timezone.make_aware(datetime.combine(self.start, time.min))

    @property
    def end_at(self):
        return timezone.make_aware(
            datetime.combine(self.end + timedelta(days=1), time.min)
        )

    def in_window(self, queryset):
        return queryset.filter(
            commit_time__gte=self.start_at, commit_time__lt=self.end_at
        )


def int_param(request, name):
    raw = request.query_params.get(name, "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError as error:
        raise ValidationError({name: "Informe um número inteiro."}) from error
    if value <= 0:
        raise ValidationError({name: "Informe um número inteiro positivo."})
    return value


def date_param(request, name):
    raw = request.query_params.get(name, "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError as error:
        raise ValidationError(
            {name: "Use uma data válida no formato AAAA-MM-DD."}
        ) from error


def history_filters(request, offering=None):
    """Valida filtros e datas antes de qualquer consulta de agregação."""
    offer = offering
    if offer is None:
        offering_id = int_param(request, "offering")
        if offering_id is not None:
            offer = get_object_or_404(
                LegacyOffering.objects.select_related("course"), pk=offering_id
            )

    exercise = None
    exercise_id = int_param(request, "exercise")
    if exercise_id is not None:
        exercise = get_object_or_404(LegacyExercise, pk=exercise_id)
        if offer is not None and exercise.offering_id != offer.id:
            raise ValidationError(
                {"exercise": "O exercício não pertence à turma informada."}
            )
        if offer is None:
            offer = exercise.offering
            offer = get_object_or_404(
                LegacyOffering.objects.select_related("course"), pk=offer.id
            )

    end = date_param(request, "end")
    start = date_param(request, "start")
    if end is None:
        end = timezone.localdate()
    if start is None:
        start = end - timedelta(days=DEFAULT_RANGE_DAYS - 1)

    days = (end - start).days + 1
    if days < 1:
        raise ValidationError(
            {"intervalo": "A data inicial deve ser anterior ou igual à final."}
        )
    if days > MAX_RANGE_DAYS:
        raise ValidationError(
            {
                "intervalo": (
                    f"O intervalo deve ter no máximo {MAX_RANGE_DAYS} dias. "
                    "Reduza as datas ou use uma janela menor."
                )
            }
        )

    bucket = request.query_params.get("bucket", "day").strip().lower()
    if bucket not in BUCKETS:
        raise ValidationError({"bucket": "Use day ou week."})

    return HistoryFilters(
        offering=offer, exercise=exercise, start=start, end=end, bucket=bucket
    )


def submission_queryset(filters):
    queryset = LegacySubmission.objects.all()
    if filters.offering is not None:
        queryset = queryset.filter(exercise__offering_id=filters.offering.id)
    if filters.exercise is not None:
        queryset = queryset.filter(exercise_id=filters.exercise.id)
    return filters.in_window(queryset)


def aggregate_summary(queryset):
    return queryset.aggregate(
        submissions=Count("id"),
        students=Count("user_email", distinct=True),
        graded=Count("id", filter=GRADED),
        completed_students=Count("user_email", distinct=True, filter=COMPLETED),
        mean=Avg("score", filter=GRADED),
        median=Median("score", filter=GRADED),
        minimum=Min("score", filter=GRADED),
        maximum=Max("score", filter=GRADED),
    )


def aggregate_timings(queryset):
    """Fila = início da compilação - envio; correção = fim - início."""
    queued = Q(
        compilation_started__isnull=False,
        compilation_started__gte=F("commit_time"),
    )
    graded = Q(
        compilation_started__isnull=False,
        compilation_finished__isnull=False,
        compilation_finished__gte=F("compilation_started"),
    )
    timed = queryset.annotate(
        queue_s=Case(
            When(
                queued,
                then=Extract(F("compilation_started") - F("commit_time"), "epoch"),
            ),
            output_field=FloatField(),
        ),
        grading_s=Case(
            When(
                graded,
                then=Extract(
                    F("compilation_finished") - F("compilation_started"), "epoch"
                ),
            ),
            output_field=FloatField(),
        ),
    )
    result = timed.aggregate(
        queue_samples=Count("queue_s"),
        queue_mean=Avg("queue_s"),
        queue_median=Median("queue_s"),
        grading_samples=Count("grading_s"),
        grading_mean=Avg("grading_s"),
        grading_median=Median("grading_s"),
    )
    return {
        "queue": {
            "samples": result["queue_samples"],
            "mean_seconds": number(result["queue_mean"]),
            "median_seconds": number(result["queue_median"]),
        },
        "grading": {
            "samples": result["grading_samples"],
            "mean_seconds": number(result["grading_mean"]),
            "median_seconds": number(result["grading_median"]),
        },
    }


def totals_data(queryset, enrolled_students):
    summary = aggregate_summary(queryset)
    completed = summary["completed_students"]
    graded = summary["graded"]
    return {
        "submissions": summary["submissions"],
        "students": summary["students"],
        "graded": graded,
        "pending": summary["submissions"] - graded,
        "completed_students": completed,
        "enrolled_students": enrolled_students,
        "completion_rate": rate(completed, enrolled_students),
        "mean": number(summary["mean"]),
        "median": number(summary["median"]),
        "min": number(summary["minimum"]),
        "max": number(summary["maximum"]),
        "timings": aggregate_timings(queryset),
    }


def bucket_key(value):
    """TruncDate/TruncWeek devolvem datetime; a série usa datas ISO."""
    if value is None:
        return None
    return value.date() if isinstance(value, datetime) else value


def fill_buckets(start, end, bucket, rows):
    """Série contínua, inclusive dias/semanas sem entregas."""
    values = {bucket_key(row["bucket"]): row for row in rows}
    if bucket == "week":
        current = start - timedelta(days=start.weekday())
        last = end - timedelta(days=end.weekday())
        step = timedelta(days=7)
    else:
        current = start
        last = end
        step = timedelta(days=1)

    series = []
    while current <= last:
        row = values.get(current)
        statuses = (
            {
                str(status): count
                for status, count in (row.get("by_status") or {}).items()
            }
            if row
            else {}
        )
        series.append(
            {
                "date": current.isoformat(),
                "total": row["total"] if row else 0,
                "students": row["students"] if row else 0,
                "graded": row["graded"] if row else 0,
                "mean": number(row["mean"]) if row else None,
                "median": number(row["median"]) if row else None,
                "by_status": statuses,
            }
        )
        current += step
    return series


def daily_series(queryset, filters):
    trunc = TruncDate if filters.bucket == "day" else TruncWeek
    rows = list(
        queryset.annotate(bucket=trunc("commit_time"))
        .values("bucket")
        .annotate(
            total=Count("id"),
            students=Count("user_email", distinct=True),
            graded=Count("id", filter=GRADED),
            mean=Avg("score", filter=GRADED),
            median=Median("score", filter=GRADED),
        )
        .order_by("bucket")
    )
    status_rows = list(
        queryset.annotate(bucket=trunc("commit_time"))
        .values("bucket", "status")
        .annotate(count=Count("id"))
        .order_by("bucket", "status")
    )
    by_bucket = {}
    for row in status_rows:
        by_bucket.setdefault(bucket_key(row["bucket"]), {})[row["status"]] = row[
            "count"
        ]
    for row in rows:
        row["by_status"] = by_bucket.get(bucket_key(row["bucket"]), {})
    return fill_buckets(filters.start, filters.end, filters.bucket, rows)


def status_rows(queryset):
    return [
        {
            "status": row["status"],
            "label": STATUS_LABELS.get(row["status"], f"Status {row['status']}"),
            "count": row["count"],
        }
        for row in queryset.values("status")
        .annotate(count=Count("id"))
        .order_by("status")
    ]


def grade_distribution(queryset):
    whens = [When(score__lt=1, then=Value(0))]
    whens.extend(When(score__lt=index + 1, then=Value(index)) for index in range(1, 9))
    buckets = list(
        queryset.filter(GRADED)
        .annotate(bucket=Case(*whens, default=Value(9), output_field=IntegerField()))
        .values("bucket")
        .annotate(count=Count("id"))
        .order_by("bucket")
    )
    counts = {row["bucket"]: row["count"] for row in buckets}
    samples = sum(counts.values())
    distribution = []
    for index in range(10):
        count = counts.get(index, 0)
        distribution.append(
            {
                "label": "9–10" if index == 9 else f"{index}–{index + 1}",
                "from": index,
                "to": 10 if index == 9 else index + 1,
                "count": count,
                "share": rate(count, samples) or 0,
            }
        )
    return {
        "samples": samples,
        "distribution": distribution,
    }


def exercise_aggregates(queryset, limit=MAX_EXERCISES):
    rows = list(
        queryset.values("exercise_id")
        .annotate(
            submissions=Count("id"),
            students=Count("user_email", distinct=True),
            graded=Count("id", filter=GRADED),
            completed_students=Count("user_email", distinct=True, filter=COMPLETED),
            mean=Avg("score", filter=GRADED),
            median=Median("score", filter=GRADED),
        )
        .order_by("-submissions", "exercise_id")[: limit + 1]
    )
    return rows[:limit], len(rows) > limit


def offering_aggregates(queryset, limit=MAX_OFFERINGS):
    rows = list(
        queryset.values(
            "exercise__offering_id",
            "exercise__offering__year",
            "exercise__offering__term",
            "exercise__offering__classroom",
            "exercise__offering__course_id",
            "exercise__offering__course__code",
            "exercise__offering__course__title",
        )
        .annotate(
            submissions=Count("id"),
            students=Count("user_email", distinct=True),
            graded=Count("id", filter=GRADED),
            completed_students=Count("user_email", distinct=True, filter=COMPLETED),
            mean=Avg("score", filter=GRADED),
            median=Median("score", filter=GRADED),
        )
        .order_by(
            "-exercise__offering__year",
            "-exercise__offering__term",
            "exercise__offering_id",
        )[: limit + 1]
    )
    return rows[:limit], len(rows) > limit


def period_aggregates(queryset, limit=MAX_PERIODS):
    rows = list(
        queryset.values("exercise__offering__year", "exercise__offering__term")
        .annotate(
            offerings=Count("exercise__offering_id", distinct=True),
            submissions=Count("id"),
            students=Count("user_email", distinct=True),
            graded=Count("id", filter=GRADED),
            mean=Avg("score", filter=GRADED),
            median=Median("score", filter=GRADED),
        )
        .order_by("-exercise__offering__year", "-exercise__offering__term")[: limit + 1]
    )
    return rows[:limit], len(rows) > limit


def enrolled_by_offering(offering_ids):
    if not offering_ids:
        return {}
    rows = (
        LegacyEnrollment.objects.filter(offering_id__in=offering_ids, role=0)
        .exclude(banned=True)
        .values("offering_id")
        .annotate(count=Count("user_email", distinct=True))
    )
    return {row["offering_id"]: row["count"] for row in rows}


def offering_data(offering):
    return {
        "id": offering.id,
        "year": offering.year,
        "term": offering.term,
        "classroom": offering.classroom,
        "course_id": offering.course_id,
        "course_code": offering.course.code,
        "course_title": offering.course.title,
    }


def exercise_metadata(filters, exercise_ids):
    if filters.exercise is not None:
        return [filters.exercise], False

    if filters.offering is not None:
        queryset = LegacyExercise.objects.filter(
            offering_id=filters.offering.id
        ).order_by("-deadline", "-id")
        rows = list(queryset[: MAX_EXERCISES + 1])
        return rows[:MAX_EXERCISES], len(rows) > MAX_EXERCISES

    if not exercise_ids:
        return [], False
    rows = list(LegacyExercise.objects.filter(pk__in=exercise_ids))
    order = {identifier: index for index, identifier in enumerate(exercise_ids)}
    rows.sort(key=lambda item: order.get(item.id, MAX_EXERCISES))
    return rows, False


def exercise_rows(filters, queryset, previous_queryset, enrolled):
    aggregates, truncated = exercise_aggregates(queryset)
    by_id = {row["exercise_id"]: row for row in aggregates}
    # A comparação só interessa para os exercícios já listados no período atual.
    previous_aggregates, _ = exercise_aggregates(
        previous_queryset.filter(exercise_id__in=by_id)
    )
    previous_by_id = {row["exercise_id"]: row for row in previous_aggregates}

    metadata, metadata_truncated = exercise_metadata(filters, list(by_id))
    rows = []
    for exercise in metadata:
        data = by_id.get(exercise.id, {})
        previous = previous_by_id.get(exercise.id, {})
        denominator = enrolled.get(exercise.offering_id, 0)
        completed = data.get("completed_students", 0)
        rows.append(
            {
                "id": exercise.id,
                "title": exercise.title,
                "deadline": exercise.deadline,
                "offering_id": exercise.offering_id,
                "submissions": data.get("submissions", 0),
                "students": data.get("students", 0),
                "graded": data.get("graded", 0),
                "completed_students": completed,
                "completion_rate": rate(completed, denominator),
                "mean": number(data.get("mean")),
                "median": number(data.get("median")),
                "previous": {
                    "submissions": previous.get("submissions", 0),
                    "students": previous.get("students", 0),
                    "graded": previous.get("graded", 0),
                    "mean": number(previous.get("mean")),
                    "median": number(previous.get("median")),
                },
            }
        )
    return rows, truncated or metadata_truncated


def comparison(current, previous, key):
    current_value = current.get(key)
    previous_value = previous.get(key)
    delta = (
        None
        if current_value is None or previous_value is None
        else round(current_value - previous_value, 4)
    )
    return {
        "current": current_value,
        "previous": previous_value,
        "delta": delta,
    }


@extend_schema(
    parameters=[
        OpenApiParameter("exercise", OpenApiTypes.INT, description="ID do exercício"),
        OpenApiParameter(
            "start", OpenApiTypes.DATE, description="Data inicial (AAAA-MM-DD)"
        ),
        OpenApiParameter(
            "end", OpenApiTypes.DATE, description="Data final (AAAA-MM-DD)"
        ),
        OpenApiParameter(
            "bucket",
            OpenApiTypes.STR,
            description="day (padrão) ou week",
        ),
    ],
    responses={200: OpenApiTypes.OBJECT},
)
class OfferingHistoryStatistics(AcademicView):
    """Histórico de uma turma; exige professor da turma ou administrador."""

    def get(self, request, pk):
        account = (
            LegacyUser.objects.only("email", "type", "confirmed")
            .filter(email=request.user.get_username())
            .first()
        )
        if account is None or not account.confirmed:
            raise PermissionDenied
        offering = get_object_or_404(
            LegacyOffering.objects.select_related("course"), pk=pk
        )
        access = OfferingAccess.for_account(account, pk)
        if not access.can_read_offering():
            raise Http404
        if not (access.is_admin or access.role == 2):
            raise PermissionDenied
        filters = history_filters(request, offering=offering)
        return Response(build_history(filters))


@extend_schema(
    parameters=[
        OpenApiParameter("offering", OpenApiTypes.INT, description="ID da turma"),
        OpenApiParameter("exercise", OpenApiTypes.INT, description="ID do exercício"),
        OpenApiParameter(
            "start", OpenApiTypes.DATE, description="Data inicial (AAAA-MM-DD)"
        ),
        OpenApiParameter(
            "end", OpenApiTypes.DATE, description="Data final (AAAA-MM-DD)"
        ),
        OpenApiParameter(
            "bucket",
            OpenApiTypes.STR,
            description="day (padrão) ou week",
        ),
    ],
    responses={200: OpenApiTypes.OBJECT},
)
class AdministrationHistoryStatistics(AdministrationView):
    """Visão global (ou de uma turma) para administradores."""

    def get(self, request):
        filters = history_filters(request)
        return Response(build_history(filters))


def build_history(filters):
    queryset = submission_queryset(filters)
    previous_end = filters.start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=(filters.end - filters.start).days)
    previous_filters = HistoryFilters(
        offering=filters.offering,
        exercise=filters.exercise,
        start=previous_start,
        end=previous_end,
        bucket=filters.bucket,
    )
    previous_queryset = submission_queryset(previous_filters)

    offering_rows, offerings_truncated = offering_aggregates(queryset)
    period_rows, periods_truncated = period_aggregates(queryset)

    offering_ids = {row["exercise__offering_id"] for row in offering_rows}
    if filters.offering is not None:
        offering_ids.add(filters.offering.id)
    if filters.exercise is not None:
        offering_ids.add(filters.exercise.offering_id)
    enrolled = enrolled_by_offering(offering_ids)
    enrolled_total = sum(enrolled.values())

    totals = totals_data(queryset, enrolled_total)
    previous_totals = totals_data(previous_queryset, enrolled_total)

    rows, exercises_truncated = exercise_rows(
        filters, queryset, previous_queryset, enrolled
    )

    by_offering = []
    for row in offering_rows:
        identifier = row["exercise__offering_id"]
        completed = row["completed_students"]
        by_offering.append(
            {
                "id": identifier,
                "year": row["exercise__offering__year"],
                "term": row["exercise__offering__term"],
                "classroom": row["exercise__offering__classroom"],
                "course_id": row["exercise__offering__course_id"],
                "course_code": row["exercise__offering__course__code"],
                "course_title": row["exercise__offering__course__title"],
                "submissions": row["submissions"],
                "students": row["students"],
                "graded": row["graded"],
                "completed_students": completed,
                "enrolled_students": enrolled.get(identifier, 0),
                "completion_rate": rate(completed, enrolled.get(identifier, 0)),
                "mean": number(row["mean"]),
                "median": number(row["median"]),
            }
        )
    if not by_offering and filters.offering is not None:
        by_offering.append(
            {
                **offering_data(filters.offering),
                "submissions": 0,
                "students": 0,
                "graded": 0,
                "completed_students": 0,
                "enrolled_students": enrolled.get(filters.offering.id, 0),
                "completion_rate": rate(0, enrolled.get(filters.offering.id, 0)),
                "mean": None,
                "median": None,
            }
        )

    by_period = [
        {
            "period": f"{row['exercise__offering__year']}/{row['exercise__offering__term']}",
            "offerings": row["offerings"],
            "submissions": row["submissions"],
            "students": row["students"],
            "graded": row["graded"],
            "mean": number(row["mean"]),
            "median": number(row["median"]),
        }
        for row in period_rows
    ]

    scope = {
        "offering": offering_data(filters.offering) if filters.offering else None,
        "exercise": (
            {
                "id": filters.exercise.id,
                "title": filters.exercise.title,
                "deadline": filters.exercise.deadline,
            }
            if filters.exercise
            else None
        ),
        "start": filters.start.isoformat(),
        "end": filters.end.isoformat(),
        "bucket": filters.bucket,
        "timezone": settings.TIME_ZONE,
        "approval_threshold": APPROVAL_SCORE,
    }

    return {
        "generated_at": timezone.now(),
        "scope": scope,
        "limits": {
            "max_range_days": MAX_RANGE_DAYS,
            "default_range_days": DEFAULT_RANGE_DAYS,
            "max_exercises": MAX_EXERCISES,
            "max_offerings": MAX_OFFERINGS,
            "max_periods": MAX_PERIODS,
            "truncated": {
                "exercises": exercises_truncated,
                "offerings": offerings_truncated,
                "periods": periods_truncated,
            },
        },
        "totals": totals,
        "by_day": daily_series(queryset, filters),
        "by_status": status_rows(queryset),
        "grades": {
            **grade_distribution(queryset),
            "mean": totals["mean"],
            "median": totals["median"],
            "min": totals["min"],
            "max": totals["max"],
        },
        "by_exercise": rows,
        "by_offering": by_offering,
        "by_period": by_period,
        "previous_period": {
            "start": previous_start.isoformat(),
            "end": previous_end.isoformat(),
            "totals": previous_totals,
        },
        "comparison": {
            key: comparison(totals, previous_totals, key)
            for key in (
                "submissions",
                "students",
                "graded",
                "mean",
                "median",
                "completion_rate",
            )
        },
    }
