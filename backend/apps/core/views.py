from django.conf import settings
from django.db import InterfaceError, OperationalError, connection
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Gauge,
    generate_latest,
)
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthResponse(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok"])


class HealthView(APIView):
    authentication_classes = ()
    permission_classes = ()

    @extend_schema(responses=HealthResponse)
    def get(self, request):
        return Response({"status": "ok"})


class ReadinessView(APIView):
    authentication_classes = ()
    permission_classes = ()

    @extend_schema(responses={200: {"type": "object"}, 503: {"type": "object"}})
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except OperationalError, InterfaceError:
            return Response({"status": "unavailable"}, status=503)
        return Response({"status": "ready"})


def metrics(request):
    body = generate_latest()
    if settings.RUNCODES_GRADING_METRICS:
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT count(*) FROM commits WHERE status=9 AND grading_exhausted_at IS NOT NULL"
                )
                count = cursor.fetchone()[0]
        except OperationalError, InterfaceError:
            return HttpResponse(status=503)
        registry = CollectorRegistry()
        Gauge(
            "runcodes_grading_exhausted_submissions",
            "Submissions awaiting intervention after exhausting grading retries",
            registry=registry,
        ).set(count)
        body += generate_latest(registry)
    return HttpResponse(body, content_type=CONTENT_TYPE_LATEST)
