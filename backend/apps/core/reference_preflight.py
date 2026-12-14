from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from .academic import AcademicView
from .models import LegacyExercise, LegacyExerciseCase
from .student_preview import accepted_formats
from .teaching import require_teacher
from .teaching_assets import CASE_FILES, case_root, contained
from .zip_views import ZipInspectInput, ZipInspectionData, inspect_exercise_zip

CASE_CHECK_LIMIT = 200


class ConfigurationIssueData(serializers.Serializer):
    case_id = serializers.IntegerField()
    message = serializers.CharField()


class ReferencePreflightData(serializers.Serializer):
    total_cases = serializers.IntegerField()
    checked_cases = serializers.IntegerField()
    issues = ConfigurationIssueData(many=True)
    project = ZipInspectionData(allow_null=True)


def case_configuration(cases, root=case_root):
    issues = []
    for case_id, cpu_time in cases:
        directory = root(case_id)
        messages = []
        if not contained(directory, CASE_FILES["input"]).is_file():
            messages.append("Entrada ausente no armazenamento.")
        if not contained(directory, CASE_FILES["output"]).is_file():
            messages.append("Saída esperada ausente no armazenamento.")
        if not cpu_time or cpu_time < 0:
            messages.append("O limite de tempo do caso deve ser positivo.")
        issues.extend({"case_id": case_id, "message": message} for message in messages)
    return issues


class ReferencePreflightView(AcademicView):
    parser_classes = (MultiPartParser,)

    @extend_schema(request=ZipInspectInput, responses=ReferencePreflightData)
    def post(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk, removed=False)
        require_teacher(self.access(request, exercise.offering_id))
        if exercise.type == 1:
            raise ValidationError("O exercício usa avaliação manual.")
        form = ZipInspectInput(data=request.data)
        form.is_valid(raise_exception=True)
        if len(request.FILES.getlist("file")) != 1:
            raise ValidationError({"file": "Envie um arquivo por vez."})
        upload = form.validated_data["file"]
        name = upload.name.lower()
        formats = sorted(
            accepted_formats(exercise),
            key=lambda item: len(item["extension"]),
            reverse=True,
        )
        selected = next(
            (item for item in formats if name.endswith("." + item["extension"])), None
        )
        if selected is None:
            raise ValidationError(
                {"file": "Formato não permitido para este exercício."}
            )
        if upload.size > selected["max_bytes"]:
            raise ValidationError(
                {"file": f"O arquivo excede {selected['max_bytes']} bytes."}
            )

        source = exercise.real_id if exercise.ghost else exercise.pk
        project = None
        if selected["extension"] == "zip":
            project = ZipInspectionData(inspect_exercise_zip(upload, exercise)).data

        cases = LegacyExerciseCase.objects.filter(exercise_id=source).order_by("id")
        selected_cases = list(cases.values_list("pk", "cputime")[:CASE_CHECK_LIMIT])
        return Response(
            {
                "total_cases": cases.count(),
                "checked_cases": len(selected_cases),
                "issues": case_configuration(selected_cases),
                "project": project,
            }
        )
