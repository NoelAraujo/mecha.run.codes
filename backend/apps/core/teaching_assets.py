import base64
import binascii
import math
import re
import stat
import unicodedata
import zipfile
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from django.conf import settings
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from .academic import AcademicView
from .case_groups import (
    CTEST_GROUP_FILENAME,
    MAX_CASE_WEIGHT,
    case_group,
    resolved_case_weight,
    save_case_weight,
)
from .models import (
    ExerciseCaseWeight,
    LegacyCaseResult,
    LegacyCompilationFile,
    LegacyExercise,
    LegacyExerciseCase,
    LegacyExerciseCaseFile,
    LegacySubmission,
)
from .teaching import require_teacher

MAX_BYTES = 1_000_000
CTEST_SUITE_FILENAME = "ctest-suite.zip"
RESERVED_CASE_FILENAMES = (CTEST_SUITE_FILENAME, CTEST_GROUP_FILENAME)
MAX_CTEST_SUITE_BYTES = 10_000_000
MAX_CTEST_SUITE_FILES = 200
MAX_CTEST_SUITE_EXPANDED_BYTES = 25_000_000
CASE_FILES = {"input": "in", "output": "out"}
SAFE_CASE_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
CTEST_FILE_SUFFIXES = {
    ".cmake",
    ".cpp",
    ".cc",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".hxx",
    ".txt",
    ".dat",
    ".csv",
    ".json",
    ".in",
    ".out",
    # Data sets and prebuilt helper libraries used by lab packages.
    ".tsp",
    ".asc",
    ".bz2",
    ".a",
}


@dataclass(frozen=True)
class CTestSuiteInfo:
    filename: str
    file_count: int
    expanded_bytes: int


def ctest_mode_for_cases(case_ids: set[int], ctest_case_ids: set[int]) -> bool:
    """Return whether any case in an exercise uses CTest."""
    return bool(case_ids.intersection(ctest_case_ids))


def exercise_uses_ctest(exercise_id: int) -> bool:
    case_ids = set(
        LegacyExerciseCase.objects.filter(exercise_id=exercise_id).values_list(
            "pk", flat=True
        )
    )
    ctest_case_ids = set(
        LegacyExerciseCaseFile.objects.filter(
            exercise_case_id__in=case_ids, path=CTEST_SUITE_FILENAME
        ).values_list("exercise_case_id", flat=True)
    )
    return ctest_mode_for_cases(case_ids, ctest_case_ids)


def validate_ctest_submission_language(
    exercise_id: int, extension: str, language: str = ""
) -> None:
    """Keep CTest cases on a C++ grading image while allowing mixed case modes."""
    if exercise_uses_ctest(exercise_id) and not (
        extension == "cpp" or (extension == "zip" and language == "cpp")
    ):
        raise ValueError(
            "Este exercício tem casos GoogleTest/CTest e precisa de uma entrega C++."
        )


def inspect_ctest_suite(upload) -> CTestSuiteInfo:
    """Validate an uploaded teacher test project before storing the ZIP."""
    try:
        upload.seek(0)
        uploaded_bytes = 0
        while chunk := upload.read(64 * 1024):
            uploaded_bytes += len(chunk)
            if uploaded_bytes > MAX_CTEST_SUITE_BYTES:
                raise ValueError("O pacote CTest excede o limite de 10 MB.")
        if uploaded_bytes == 0:
            raise ValueError("Envie um arquivo ZIP CTest válido.")
        upload.seek(0)
        with zipfile.ZipFile(upload) as archive:
            infos = archive.infolist()
            files = [info for info in infos if not info.is_dir()]
            if not files or len(files) > MAX_CTEST_SUITE_FILES:
                raise ValueError("O pacote CTest deve ter de 1 a 200 arquivos.")

            normalized_names: set[str] = set()
            files_by_name: list[tuple[str, zipfile.ZipInfo]] = []
            expanded_bytes = 0
            for info in infos:
                name = unicodedata.normalize("NFC", info.filename)
                # ZIP paths always use '/', reject alternate separators and traversal.
                parts = name.split("/")
                mode = info.external_attr >> 16
                if (
                    "\\" in name
                    or name.startswith("/")
                    or any(part in ("", ".", "..") for part in parts[:-1])
                    or (not info.is_dir() and parts[-1] in ("", ".", ".."))
                    or (mode and stat.S_ISLNK(mode))
                    or info.flag_bits & 0x1
                ):
                    raise ValueError(
                        "O pacote CTest contém um caminho ou arquivo inválido."
                    )
                collision_key = name.rstrip("/").casefold()
                if not collision_key or collision_key in normalized_names:
                    raise ValueError(
                        "O pacote CTest contém nomes de arquivo duplicados."
                    )
                normalized_names.add(collision_key)
                if info.is_dir():
                    continue
                suffix = Path(name).suffix.lower()
                if (
                    Path(name).name != "CMakeLists.txt"
                    and suffix not in CTEST_FILE_SUFFIXES
                ):
                    raise ValueError(
                        f"O pacote CTest contém um formato não permitido: {Path(name).name}."
                    )
                expanded_bytes += info.file_size
                if expanded_bytes > MAX_CTEST_SUITE_EXPANDED_BYTES:
                    raise ValueError("O pacote CTest descompactado excede 25 MB.")
                files_by_name.append((name, info))

            names = [name for name, _ in files_by_name]
            # Accept the common ZIP layout where all files sit under one wrapper folder.
            top_level = {name.split("/", 1)[0] for name in names}
            prefix = ""
            if len(top_level) == 1 and all("/" in name for name in names):
                prefix = next(iter(top_level)) + "/"
            project_names = [name.removeprefix(prefix) for name in names]
            if "CMakeLists.txt" not in project_names:
                raise ValueError("O pacote CTest precisa ter CMakeLists.txt na raiz.")
            if not any(
                Path(name).suffix.lower() in {".cpp", ".cc", ".cxx"}
                for name in project_names
            ):
                raise ValueError(
                    "O pacote CTest precisa conter código-fonte C++ de testes."
                )

            # Read each member with a running ceiling. Central-directory sizes are untrusted.
            actual_total = 0
            for _, info in files_by_name:
                with archive.open(info) as source:
                    while chunk := source.read(64 * 1024):
                        actual_total += len(chunk)
                        if actual_total > MAX_CTEST_SUITE_EXPANDED_BYTES:
                            raise ValueError(
                                "O pacote CTest descompactado excede 25 MB."
                            )
    except (zipfile.BadZipFile, OSError, RuntimeError) as error:
        raise ValueError("Envie um arquivo ZIP CTest válido.") from error
    finally:
        upload.seek(0)
    return CTestSuiteInfo(CTEST_SUITE_FILENAME, len(files), actual_total)


def write_file(destination, chunks, *, replace=False):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        pending = Path(stream.name)
        try:
            for chunk in chunks:
                stream.write(chunk)
            stream.flush()
            if replace:
                pending.replace(destination)
            else:
                destination.hardlink_to(pending)
        finally:
            pending.unlink(missing_ok=True)


class AssetChanges:
    """Restore published files if a database write fails."""

    def __init__(self, scratch, rollback):
        self.scratch = scratch
        self.rollback = rollback

    def backup(self, target):
        temporary = self.scratch.enter_context(TemporaryDirectory(dir=target.parent))
        return Path(temporary) / target.name

    def write(self, target, chunks, *, replace=False):
        if replace and target.exists():
            backup = self.backup(target)
            backup.hardlink_to(target)
            self.rollback.callback(backup.replace, target)
            write_file(target, chunks, replace=True)
        else:
            write_file(target, chunks)
            self.rollback.callback(target.unlink, missing_ok=True)

    def remove(self, target):
        if target.exists():
            backup = self.backup(target)
            target.replace(backup)
            self.rollback.callback(backup.replace, target)


@contextmanager
def asset_transaction():
    with ExitStack() as scratch, ExitStack() as rollback:
        with transaction.atomic():
            yield AssetChanges(scratch, rollback)
        rollback.pop_all()


def contained(root, name):
    root = root.resolve()
    location = (root / name).resolve()
    if not location.is_relative_to(root) or location == root:
        raise Http404
    return location


def case_root(case_id):
    return contained(Path(settings.RUNCODES_STORAGE_ROOT) / "cases", str(case_id))


def auxiliary_root(pk):
    return contained(
        Path(settings.RUNCODES_STORAGE_ROOT) / "files" / "compilationfiles", str(pk)
    )


class CaseInput(serializers.Serializer):
    input = serializers.CharField(
        max_length=100_000, allow_blank=True, trim_whitespace=False, required=False
    )
    output = serializers.CharField(
        max_length=100_000, allow_blank=True, trim_whitespace=False, required=False
    )
    input_base64 = serializers.CharField(
        max_length=1_333_336, allow_blank=True, trim_whitespace=False, required=False
    )
    output_base64 = serializers.CharField(
        max_length=1_333_336, allow_blank=True, trim_whitespace=False, required=False
    )
    input_type = serializers.ChoiceField(choices=(1, 2), default=1)
    input_filename = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    output_filename = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    seconds = serializers.IntegerField(
        source="cputime", min_value=1, max_value=30, default=3
    )
    weight = serializers.IntegerField(min_value=0, max_value=MAX_CASE_WEIGHT, default=1)
    output_type = serializers.ChoiceField(choices=(1, 2, 3, 4), default=1)
    abs_error = serializers.FloatField(required=False, allow_null=True)
    show_input = serializers.BooleanField(default=False)
    show_expected_output = serializers.BooleanField(default=False)
    show_user_output = serializers.BooleanField(default=False)

    def validate(self, attrs):
        previous_input_type = getattr(self.instance, "input_type", 1)
        input_type = attrs.get("input_type", getattr(self.instance, "input_type", 1))
        previous_type = getattr(self.instance, "output_type", 1)
        output_type = attrs.get("output_type", previous_type)
        for key in CASE_FILES:
            binary_key = f"{key}_base64"
            if key in attrs and binary_key in attrs:
                raise serializers.ValidationError({key: "Use texto ou um arquivo."})
            if binary_key in attrs:
                try:
                    attrs[key] = base64.b64decode(attrs.pop(binary_key), validate=True)
                except (binascii.Error, ValueError) as error:
                    raise serializers.ValidationError(
                        {binary_key: "Arquivo em Base64 inválido."}
                    ) from error
                if (key == "output" and output_type in (1, 2, 4)) or (
                    key == "input" and input_type == 2
                ):
                    try:
                        attrs[key].decode()
                    except UnicodeDecodeError as error:
                        message = (
                            "Use um arquivo UTF-8 para a entrada por arquivo."
                            if key == "input"
                            else "Use um arquivo UTF-8 para comparação textual ou numérica."
                        )
                        raise serializers.ValidationError(
                            {binary_key: message}
                        ) from error
            elif key in attrs:
                if key == "output" and output_type in (3, 4):
                    message = (
                        "Envie o arquivo da saída binária."
                        if output_type == 3
                        else "Envie o arquivo da saída textual."
                    )
                    raise serializers.ValidationError({binary_key: message})
                if key == "input" and input_type == 2:
                    raise serializers.ValidationError(
                        {binary_key: "Envie o arquivo de entrada em Base64."}
                    )
                try:
                    attrs[key] = attrs[key].encode()
                except UnicodeEncodeError as error:
                    raise serializers.ValidationError(
                        {key: "Texto UTF-8 inválido."}
                    ) from error
            elif (
                not self.partial
                or (key == "output" and output_type != previous_type)
                or (key == "input" and input_type != previous_input_type)
            ):
                raise serializers.ValidationError({key: "Informe o conteúdo do caso."})
        for field, enabled, filename_key in (
            ("input", input_type == 2, "input_filename"),
            ("output", output_type == 4, "output_filename"),
        ):
            filename = attrs.get(filename_key)
            previous_filename = (
                getattr(self.instance, field, None) if self.instance else None
            )
            if enabled:
                filename = filename if filename is not None else previous_filename
                if (
                    not filename
                    or not SAFE_CASE_FILENAME.fullmatch(filename)
                    or filename in RESERVED_CASE_FILENAMES
                ):
                    raise serializers.ValidationError(
                        {filename_key: "Informe um nome de arquivo simples e seguro."}
                    )
                if not self.partial or filename_key in attrs or field in attrs:
                    attrs[filename_key] = filename
            if (
                self.partial
                and filename_key in attrs
                and field not in attrs
                and attrs[filename_key] != previous_filename
            ):
                raise serializers.ValidationError(
                    {filename_key: "Reenvie o arquivo ao alterar o nome."}
                )
            if self.partial and field not in attrs:
                attrs.pop(filename_key, None)
            elif not enabled and filename_key in attrs:
                attrs[filename_key] = None
        tolerance = attrs.get("abs_error")
        if tolerance is not None and (
            output_type != 2 or not math.isfinite(tolerance) or tolerance < 0
        ):
            raise serializers.ValidationError(
                {
                    "abs_error": "Informe uma tolerância finita e positiva ou zero para saída numérica."
                }
            )
        if output_type == 2 and ("abs_error" in attrs or previous_type != 2):
            attrs["abs_error"] = tolerance if tolerance is not None else 0
        elif "output_type" in attrs and output_type != 2:
            attrs["abs_error"] = None
        if sum(len(attrs.get(field, b"")) for field in CASE_FILES) > MAX_BYTES:
            raise serializers.ValidationError(
                "A entrada e a saída devem somar até 1 MB."
            )
        return attrs


class CaseBatch(serializers.Serializer):
    cases = CaseInput(many=True, allow_empty=False, max_length=25)

    def validate_cases(self, rows):
        if sum(len(row[key]) for row in rows for key in CASE_FILES) > MAX_BYTES:
            raise serializers.ValidationError("O lote deve ter até 1 MB.")
        return rows


class CaseBatchResult(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField())


class CaseListData(serializers.ModelSerializer):
    input_filename = serializers.SerializerMethodField()
    output_filename = serializers.SerializerMethodField()
    test_group = serializers.SerializerMethodField()
    weight = serializers.SerializerMethodField()

    class Meta:
        model = LegacyExerciseCase
        fields = (
            "id",
            "test_group",
            "weight",
            "input_type",
            "input_filename",
            "output_type",
            "output_filename",
            "abs_error",
            "cputime",
            "maxmemsize",
            "stacksize",
            "file_size",
            "show_input",
            "show_expected_output",
            "show_user_output",
        )

    def get_test_group(self, case) -> str | None:
        group = case_group(case.pk)
        return group["group"] if group else None

    def get_weight(self, case) -> int:
        return resolved_case_weight(case)

    def get_input_filename(self, case) -> str | None:
        return case.input if case.input_type == 2 else None

    def get_output_filename(self, case) -> str | None:
        return case.output if case.output_type == 4 else None


class CaseDetailData(CaseListData):
    input = serializers.CharField(allow_null=True)
    output = serializers.CharField(allow_null=True)
    input_base64 = serializers.CharField(allow_null=True)
    output_base64 = serializers.CharField(allow_null=True)

    class Meta(CaseListData.Meta):
        fields = CaseListData.Meta.fields + (
            "input",
            "output",
            "input_base64",
            "output_base64",
        )


def case_contents(case):
    data = CaseListData(case).data
    for key, filename in CASE_FILES.items():
        is_case_file = (key == "input" and case.input_type == 2) or (
            key == "output" and case.output_type == 4
        )
        target = contained(
            case_root(case.pk),
            f"files/{case.input}" if key == "input" and is_case_file else filename,
        )
        data[key], data[f"{key}_base64"] = None, None
        try:
            with target.open("rb") as file:
                content = file.read(MAX_BYTES + 1)
        except FileNotFoundError:
            if not is_case_file:
                data[key] = getattr(case, key)
            continue
        if len(content) > MAX_BYTES:
            raise ValidationError(
                "O caso legado excede o limite para edição interativa."
            )
        if is_case_file or (key == "output" and case.output_type == 3):
            data[f"{key}_base64"] = base64.b64encode(content).decode()
            continue
        try:
            data[key] = content.decode()
        except UnicodeDecodeError:
            data[f"{key}_base64"] = base64.b64encode(content).decode()
    return data


class ExerciseAssetsView(AcademicView):
    def exercise(self, request, pk, *, modifying=False, cases=False):
        queryset = LegacyExercise.objects.filter(removed=False, ghost=False)
        if modifying:
            queryset = queryset.select_for_update()
        exercise = get_object_or_404(queryset, pk=pk)
        require_teacher(self.access(request, exercise.offering_id))
        if modifying and cases and exercise.type == 1:
            raise ValidationError(
                "Exercícios de avaliação manual não usam casos de teste."
            )
        if (
            modifying
            and LegacySubmission.objects.filter(
                exercise=exercise, status__in=(0, 1, 2, 3, 10, 11)
            ).exists()
        ):
            raise ValidationError("Aguarde a correção das entregas em processamento.")
        return exercise


class TeachingCases(ExerciseAssetsView):
    @extend_schema(responses=CaseListData(many=True))
    def get(self, request, pk):
        exercise = self.exercise(request, pk)
        cases = (
            LegacyExerciseCase.objects.select_related("case_weight")
            .filter(exercise=exercise)
            .order_by("id")
        )
        return Response(CaseListData(cases, many=True).data)

    @extend_schema(request=CaseBatch, responses={201: CaseBatchResult})
    def post(self, request, pk):
        self.exercise(request, pk)
        data = CaseBatch(data=request.data)
        data.is_valid(raise_exception=True)
        ids = []
        with asset_transaction() as changes:
            exercise = self.exercise(request, pk, modifying=True, cases=True)
            for row in data.validated_data["cases"]:
                contents = {key: row.pop(key) for key in CASE_FILES}
                input_type = row.pop("input_type", 1)
                input_filename = row.pop("input_filename", None)
                output_filename = row.pop("output_filename", None)
                weight = row.pop("weight", 1)
                case = LegacyExerciseCase.objects.create(
                    exercise=exercise,
                    input_type=input_type,
                    input=input_filename if input_type == 2 else None,
                    output=output_filename if row.get("output_type") == 4 else None,
                    maxmemsize=128,
                    stacksize=16,
                    file_size=1024,
                    last_update=timezone.now(),
                    **row,
                )
                if weight != 1:
                    save_case_weight(case.pk, weight)
                ids.append(case.pk)
                for key, filename in CASE_FILES.items():
                    if key == "input" and input_type == 2:
                        input_file = contained(
                            case_root(case.pk), f"files/{input_filename}"
                        )
                        changes.write(input_file, [contents[key]])
                        LegacyExerciseCaseFile.objects.create(
                            exercise_case=case, path=input_filename
                        )
                        changes.write(contained(case_root(case.pk), filename), [b""])
                        continue
                    changes.write(
                        contained(case_root(case.pk), filename), [contents[key]]
                    )
        return Response({"ids": ids}, status=201)


class CaseAssetsView(ExerciseAssetsView):
    def case(self, request, pk, case_id, *, modifying=False):
        exercise = self.exercise(request, pk, modifying=modifying, cases=True)
        cases = LegacyExerciseCase.objects.filter(exercise=exercise)
        if modifying:
            cases = cases.select_for_update()
        return get_object_or_404(cases, pk=case_id)


class TeachingCaseDetail(CaseAssetsView):
    @extend_schema(responses=CaseDetailData)
    def get(self, request, pk, case_id):
        return Response(case_contents(self.case(request, pk, case_id)))

    @extend_schema(request=CaseInput, responses=CaseDetailData)
    def patch(self, request, pk, case_id):
        with asset_transaction() as changes:
            case = self.case(request, pk, case_id, modifying=True)
            form = CaseInput(case, data=request.data, partial=True)
            form.is_valid(raise_exception=True)
            values = form.validated_data
            weight = values.pop("weight", None)
            if weight is not None and case_group(case.pk):
                raise ValidationError(
                    {
                        "weight": "O peso deste caso é definido pelo pacote de testes do exercício."
                    }
                )
            input_type = values.pop("input_type", case.input_type)
            output_type = values.get("output_type", case.output_type)
            for key, filename_key, file_type in (
                ("input", "input_filename", input_type == 2),
                ("output", "output_filename", output_type == 4),
            ):
                if key not in values:
                    continue
                content = values[key]
                if key == "input" and file_type:
                    new_name = values.pop(filename_key, case.input)
                    if case.input_type == 2 and case.input and case.input != new_name:
                        old_path = contained(case_root(case.pk), f"files/{case.input}")
                        changes.remove(old_path)
                        LegacyExerciseCaseFile.objects.filter(
                            exercise_case=case, path=case.input
                        ).delete()
                    changes.write(
                        contained(case_root(case.pk), f"files/{new_name}"),
                        [content],
                        replace=case.input_type == 2 and case.input == new_name,
                    )
                    if not LegacyExerciseCaseFile.objects.filter(
                        exercise_case=case, path=new_name
                    ).exists():
                        LegacyExerciseCaseFile.objects.create(
                            exercise_case=case, path=new_name
                        )
                    values[key] = new_name
                elif key == "output" and file_type:
                    values[key] = values.pop(filename_key, case.output)
                    target = contained(case_root(case.pk), CASE_FILES[key])
                    changes.write(target, [content], replace=True)
                else:
                    if key == "input" and case.input_type == 2 and case.input:
                        old_path = contained(case_root(case.pk), f"files/{case.input}")
                        changes.remove(old_path)
                        LegacyExerciseCaseFile.objects.filter(
                            exercise_case=case, path=case.input
                        ).delete()
                    target = contained(case_root(case.pk), CASE_FILES[key])
                    changes.write(target, [content], replace=True)
                    values[key] = None
                    values[f"{key}_md5"] = None
            values["input_type"] = input_type
            values["last_update"] = timezone.now()
            LegacyExerciseCase.objects.filter(pk=case.pk).update(**values)
            if weight is not None:
                save_case_weight(case.pk, weight)
            case.refresh_from_db()
            data = case_contents(case)
        return Response(data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk, case_id):
        with asset_transaction() as changes:
            case = self.case(request, pk, case_id, modifying=True)
            reject_group_case(case)
            if LegacyCaseResult.objects.filter(exercise_case=case).exists():
                raise ValidationError("Este caso possui resultados no histórico.")
            changes.remove(case_root(case.pk))
            ExerciseCaseWeight.objects.filter(exercise_case=case).delete()
            case.delete()
        return Response(status=204)


class AuxiliaryFile(serializers.Serializer):
    file = serializers.FileField()


class AuxiliaryFileData(serializers.ModelSerializer):
    class Meta:
        model = LegacyCompilationFile
        fields = ("id", "path")


class CaseFileData(serializers.ModelSerializer):
    class Meta:
        model = LegacyExerciseCaseFile
        fields = ("id", "path")


class CTestSuiteUpload(serializers.Serializer):
    file = serializers.FileField()


class CTestSuiteData(serializers.Serializer):
    filename = serializers.CharField(allow_null=True)
    size_bytes = serializers.IntegerField(min_value=0)


def reject_group_case(case):
    if case_group(case.pk):
        raise ValidationError(
            "Este caso pertence ao pacote de testes do exercício; altere o pacote."
        )


class TeachingCaseCTestSuite(CaseAssetsView):
    """Teacher-only upload endpoint for the reserved CTest suite attachment."""

    parser_classes = (MultiPartParser,)

    @staticmethod
    def metadata(case):
        record = LegacyExerciseCaseFile.objects.filter(
            exercise_case=case, path=CTEST_SUITE_FILENAME
        ).first()
        if record is None:
            return {"filename": None, "size_bytes": 0}
        target = contained(case_root(case.pk), f"files/{CTEST_SUITE_FILENAME}")
        try:
            size = target.stat().st_size
        except FileNotFoundError:
            raise Http404 from None
        return {"filename": CTEST_SUITE_FILENAME, "size_bytes": size}

    @extend_schema(responses=CTestSuiteData)
    def get(self, request, pk, case_id):
        case = self.case(request, pk, case_id)
        return Response(CTestSuiteData(self.metadata(case)).data)

    @extend_schema(request=CTestSuiteUpload, responses={200: CTestSuiteData})
    def put(self, request, pk, case_id):
        form = CTestSuiteUpload(data=request.data)
        form.is_valid(raise_exception=True)
        upload = form.validated_data["file"]
        try:
            inspect_ctest_suite(upload)
        except ValueError as error:
            raise ValidationError({"file": str(error)}) from error
        with asset_transaction() as changes:
            case = self.case(request, pk, case_id, modifying=True)
            reject_group_case(case)
            target = contained(case_root(case.pk), f"files/{CTEST_SUITE_FILENAME}")
            changes.write(
                target,
                limited_upload_chunks(upload, MAX_CTEST_SUITE_BYTES),
                replace=target.exists(),
            )
            record, _ = LegacyExerciseCaseFile.objects.get_or_create(
                exercise_case=case,
                path=CTEST_SUITE_FILENAME,
                defaults={"created_at": timezone.now()},
            )
            # Repair duplicates created by older or manual imports; the engine
            # uses the reserved name as the suite marker and must see it once.
            LegacyExerciseCaseFile.objects.filter(
                exercise_case=case, path=CTEST_SUITE_FILENAME
            ).exclude(pk=record.pk).delete()
        return Response(CTestSuiteData(self.metadata(case)).data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk, case_id):
        with asset_transaction() as changes:
            case = self.case(request, pk, case_id, modifying=True)
            reject_group_case(case)
            record = LegacyExerciseCaseFile.objects.filter(
                exercise_case=case, path=CTEST_SUITE_FILENAME
            ).first()
            if record is None:
                raise Http404
            changes.remove(
                contained(case_root(case.pk), f"files/{CTEST_SUITE_FILENAME}")
            )
            LegacyExerciseCaseFile.objects.filter(
                exercise_case=case, path=CTEST_SUITE_FILENAME
            ).delete()
        return Response(status=204)


def upload_file(request, root, changes):
    form = AuxiliaryFile(data=request.data)
    form.is_valid(raise_exception=True)
    file = form.validated_data["file"]
    if file.name in RESERVED_CASE_FILENAMES:
        raise ValidationError(
            {"file": "Use a opção específica para enviar o pacote GoogleTest/CTest."}
        )
    if file.size > MAX_BYTES or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", file.name
    ):
        raise ValidationError({"file": "Use um nome simples e um arquivo de até 1 MB."})
    try:
        changes.write(contained(root, file.name), file.chunks())
    except FileExistsError as error:
        raise ValidationError(
            {"file": "Já existe um arquivo com esse nome."}
        ) from error
    return file.name


def limited_upload_chunks(upload, limit):
    written = 0
    for chunk in upload.chunks():
        written += len(chunk)
        if written > limit:
            raise ValidationError({"file": "O pacote CTest excede o limite de 10 MB."})
        yield chunk


def download_file(root, name):
    target = contained(root, name)
    if not target.is_file():
        raise Http404
    return FileResponse(
        target.open("rb"),
        as_attachment=True,
        filename=target.name,
        content_type="application/octet-stream",
    )


class TeachingAuxiliaryFiles(ExerciseAssetsView):
    parser_classes = (MultiPartParser,)

    @extend_schema(responses=AuxiliaryFileData(many=True))
    def get(self, request, pk):
        exercise = self.exercise(request, pk)
        files = LegacyCompilationFile.objects.filter(exercise=exercise).order_by("id")
        return Response(AuxiliaryFileData(files, many=True).data)

    @extend_schema(request=AuxiliaryFile, responses={201: AuxiliaryFileData})
    def post(self, request, pk):
        with asset_transaction() as changes:
            exercise = self.exercise(request, pk, modifying=True)
            name = upload_file(request, auxiliary_root(pk), changes)
            record = LegacyCompilationFile.objects.create(exercise=exercise, path=name)
        return Response(AuxiliaryFileData(record).data, status=201)


class TeachingAuxiliaryFileDetail(ExerciseAssetsView):
    def file(self, request, pk, file_id, *, modifying=False):
        exercise = self.exercise(request, pk, modifying=modifying)
        return get_object_or_404(LegacyCompilationFile, exercise=exercise, pk=file_id)

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk, file_id):
        record = self.file(request, pk, file_id)
        return download_file(auxiliary_root(pk), record.path)

    @extend_schema(responses={204: None})
    def delete(self, request, pk, file_id):
        with asset_transaction() as changes:
            record = self.file(request, pk, file_id, modifying=True)
            changes.remove(contained(auxiliary_root(pk), record.path))
            record.delete()
        return Response(status=204)


class TeachingCaseFiles(CaseAssetsView):
    parser_classes = (MultiPartParser,)

    @extend_schema(responses=CaseFileData(many=True))
    def get(self, request, pk, case_id):
        case = self.case(request, pk, case_id)
        files = LegacyExerciseCaseFile.objects.filter(exercise_case=case).order_by("id")
        return Response(CaseFileData(files, many=True).data)

    @extend_schema(request=AuxiliaryFile, responses={201: CaseFileData})
    def post(self, request, pk, case_id):
        with asset_transaction() as changes:
            case = self.case(request, pk, case_id, modifying=True)
            name = upload_file(request, contained(case_root(case_id), "files"), changes)
            record = LegacyExerciseCaseFile.objects.create(
                exercise_case=case, path=name, created_at=timezone.now()
            )
        return Response(CaseFileData(record).data, status=201)


class TeachingCaseFileDetail(CaseAssetsView):
    def file(self, request, pk, case_id, file_id, *, modifying=False):
        case = self.case(request, pk, case_id, modifying=modifying)
        return get_object_or_404(LegacyExerciseCaseFile, exercise_case=case, pk=file_id)

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk, case_id, file_id):
        record = self.file(request, pk, case_id, file_id)
        return download_file(contained(case_root(case_id), "files"), record.path)

    @extend_schema(responses={204: None})
    def delete(self, request, pk, case_id, file_id):
        with asset_transaction() as changes:
            record = self.file(request, pk, case_id, file_id, modifying=True)
            if record.path in RESERVED_CASE_FILENAMES:
                raise ValidationError(
                    "Remova o pacote CTest pela opção específica do caso."
                )
            root = contained(case_root(case_id), "files")
            changes.remove(contained(root, record.path))
            record.delete()
        return Response(status=204)
