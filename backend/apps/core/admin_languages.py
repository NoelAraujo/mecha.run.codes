"""Gestão administrativa de linguagens, formatos e compilação local de imagens."""

from __future__ import annotations

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .access import IsInstitutionAdmin
from .image_builder import (
    available_versions_for_slug,
    cached_versions_by_slug,
    image_prefix,
    latest_builds_by_slug,
    list_installed_image_slugs,
    refresh_version_catalog,
    start_image_build,
    validate_build_version,
)
from .models import LegacyAllowedFile

SLUG_BY_EXTENSION: dict[str, str] = {
    "py": "python",
    "c": "c",
    "omp.c": "c-omp",
    "mpi.c": "c-omp-mpi",
    "cpp": "cpp",
    "cc": "cpp",
    "cxx": "cpp",
    "omp.cpp": "cpp-omp",
    "mpi.cpp": "cpp-omp-mpi",
    "java": "java",
    "rs": "rust",
    "go": "go",
    "cs": "dotnet",
    "f": "fortran",
    "f90": "fortran",
    "hs": "haskell",
    "jl": "julia",
    "lua": "lua",
    "m": "octave",
    "pas": "pascal",
    "por": "portugol",
    "pl": "prolog",
    "r": "r",
    "v": "verilog",
    "vhd": "vhdl",
    "vhdl": "vhdl",
    "zig": "zig",
}


def compiler_slug_for_extension(extension: str | None) -> str | None:
    if not extension:
        return None
    normalized = extension.strip().lower().removeprefix("*.").removeprefix(".")
    return SLUG_BY_EXTENSION.get(normalized)


def compiler_image_for_extension(extension: str | None) -> str | None:
    slug = compiler_slug_for_extension(extension)
    if not slug:
        return None
    return f"{image_prefix()}-{slug}"


def _serialize_language(
    item,
    installed_slugs: set[str],
    builds: dict,
    cached_versions: dict[str, list[str]] | None = None,
) -> dict:
    slug = compiler_slug_for_extension(item.extension)
    if not slug:
        image_status = "not_required"
        build_progress = 100
        build_stage = "Não requer imagem"
        build_error = ""
        effective_available = bool(item.available)
    else:
        build = builds.get(slug)
        if build is not None and build.status in ("queued", "building"):
            image_status = build.status
            build_progress = int(build.progress)
            build_stage = build.stage or "Compilando…"
            build_error = ""
            effective_available = False
        elif slug in installed_slugs:
            image_status = "ready"
            build_progress = 100
            build_stage = "Pronta"
            build_error = ""
            effective_available = bool(item.available)
        elif build is not None and build.status == "failed":
            image_status = "failed"
            build_progress = int(build.progress)
            build_stage = build.stage or "Falha na compilação"
            build_error = build.error or ""
            effective_available = False
        else:
            image_status = "missing"
            build_progress = 0
            build_stage = "Não instalada"
            build_error = ""
            effective_available = False

    presets = available_versions_for_slug(slug, cached=cached_versions)
    build = builds.get(slug) if slug else None
    installed_version = ""
    if slug and image_status == "ready":
        installed_version = (
            getattr(build, "version", "") or (presets[0] if presets else "")
        )
    elif slug and build is not None and getattr(build, "version", ""):
        installed_version = build.version

    return {
        "id": item.id,
        "name": item.name,
        "extension": item.extension,
        "available": effective_available,
        "image_slug": slug,
        "image_status": image_status,
        "build_progress": build_progress,
        "build_stage": build_stage,
        "build_error": build_error,
        "installed_version": installed_version,
        "available_versions": presets,
    }


class AdminLanguageData(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    extension = serializers.CharField(read_only=True)
    available = serializers.BooleanField()
    image_slug = serializers.CharField(allow_null=True, read_only=True)
    image_status = serializers.ChoiceField(
        choices=("ready", "building", "queued", "missing", "failed", "not_required"),
        read_only=True,
    )
    build_progress = serializers.IntegerField(min_value=0, max_value=100, read_only=True)
    build_stage = serializers.CharField(allow_blank=True, read_only=True)
    build_error = serializers.CharField(allow_blank=True, read_only=True)
    installed_version = serializers.CharField(allow_blank=True, read_only=True)
    available_versions = serializers.ListField(
        child=serializers.CharField(), read_only=True
    )


class AdminLanguageBuildInput(serializers.Serializer):
    version = serializers.CharField(
        max_length=40, required=False, allow_blank=True, default=""
    )


class AdminLanguagePatchInput(serializers.Serializer):
    available = serializers.BooleanField()


class AdminLanguagesBulkInput(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=200,
    )
    available = serializers.BooleanField()


class AdminLanguagesBulkResult(serializers.Serializer):
    updated = serializers.IntegerField()
    available = serializers.BooleanField()


class AdminLanguagesView(APIView):
    """Lista todas as linguagens/formatos com status e progresso de compilação."""

    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(responses=AdminLanguageData(many=True))
    def get(self, request):
        rows = LegacyAllowedFile.objects.all().order_by("name", "id")
        installed = list_installed_image_slugs()
        builds = latest_builds_by_slug()
        cached_versions = cached_versions_by_slug()
        payload = [
            _serialize_language(row, installed, builds, cached_versions) for row in rows
        ]
        return Response(payload)


class AdminLanguageDetailView(APIView):
    """Habilita ou desabilita uma linguagem/formato para novos exercícios."""

    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(request=AdminLanguagePatchInput, responses=AdminLanguageData)
    def patch(self, request, pk: int):
        form = AdminLanguagePatchInput(data=request.data)
        form.is_valid(raise_exception=True)
        item = get_object_or_404(LegacyAllowedFile, pk=pk)
        installed = list_installed_image_slugs()
        slug = compiler_slug_for_extension(item.extension)
        if form.validated_data["available"] and slug and slug not in installed:
            return Response(
                {"detail": "Compile a imagem desta linguagem antes de ativá-la."},
                status=400,
            )
        item.available = form.validated_data["available"]
        item.save(update_fields=["available"])
        builds = latest_builds_by_slug()
        cached_versions = cached_versions_by_slug()
        return Response(_serialize_language(item, installed, builds, cached_versions))


class AdminLanguageBuildView(APIView):
    """Dispara a compilação local da imagem do motor para esta linguagem."""

    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(request=AdminLanguageBuildInput, responses={202: AdminLanguageData})
    def post(self, request, pk: int):
        item = get_object_or_404(LegacyAllowedFile, pk=pk)
        slug = compiler_slug_for_extension(item.extension)
        if not slug:
            return Response(
                {"detail": "Este formato não utiliza imagem de execução."},
                status=400,
            )
        form = AdminLanguageBuildInput(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            version = validate_build_version(form.validated_data.get("version", ""))
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        record = start_image_build(
            slug, requested_by=request.user.get_username(), version=version
        )
        cached_versions = cached_versions_by_slug()
        payload = _serialize_language(item, set(), {slug: record}, cached_versions)
        return Response(payload, status=202)


class AdminLanguagesRefreshResult(serializers.Serializer):
    updated_slugs = serializers.ListField(child=serializers.CharField())
    errors = serializers.DictField(child=serializers.CharField())
    languages = AdminLanguageData(many=True)


class AdminLanguagesRefreshVersionsView(APIView):
    """Consulta versões mais recentes nos registries e atualiza os menus."""

    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(request=None, responses=AdminLanguagesRefreshResult)
    def post(self, request):
        updated_slugs, errors = refresh_version_catalog()
        rows = LegacyAllowedFile.objects.all().order_by("name", "id")
        installed = list_installed_image_slugs()
        builds = latest_builds_by_slug()
        cached_versions = cached_versions_by_slug()
        languages = [
            _serialize_language(row, installed, builds, cached_versions) for row in rows
        ]
        return Response(
            {
                "updated_slugs": updated_slugs,
                "errors": errors,
                "languages": languages,
            }
        )


class AdminLanguagesBulkView(APIView):
    """Habilita ou desabilita múltiplas linguagens em lote."""

    permission_classes = (IsAuthenticated, IsInstitutionAdmin)

    @extend_schema(request=AdminLanguagesBulkInput, responses=AdminLanguagesBulkResult)
    def post(self, request):
        form = AdminLanguagesBulkInput(data=request.data)
        form.is_valid(raise_exception=True)
        ids = form.validated_data["ids"]
        available = form.validated_data["available"]
        with transaction.atomic():
            if available:
                installed = list_installed_image_slugs()
                candidates = LegacyAllowedFile.objects.filter(id__in=ids)
                allowed_ids = [
                    row.id
                    for row in candidates
                    if (slug := compiler_slug_for_extension(row.extension)) is None
                    or slug in installed
                ]
                updated = LegacyAllowedFile.objects.filter(id__in=allowed_ids).update(
                    available=True
                )
            else:
                updated = LegacyAllowedFile.objects.filter(id__in=ids).update(
                    available=False
                )
        return Response({"updated": updated, "available": available})
