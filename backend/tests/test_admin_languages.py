"""Contratos da gestão e compilação de imagens de linguagens no painel de administração."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core.admin_languages import (
    AdminLanguageBuildView,
    AdminLanguageDetailView,
    AdminLanguagesBulkView,
    AdminLanguagesRefreshVersionsView,
    AdminLanguagesView,
    compiler_image_for_extension,
    compiler_slug_for_extension,
)
from apps.core.image_builder import (
    available_versions_for_slug,
    build_args_for_version,
    parse_build_step,
    validate_build_version,
)


def _req(method: str, path: str, data=None, *, admin: bool = True):
    factory = APIRequestFactory()
    fn = getattr(factory, method)
    request = fn(path, data or {}, format="json")
    user = SimpleNamespace(
        is_authenticated=True,
        get_username=lambda: "admin@example.invalid" if admin else "prof@example.invalid",
    )
    force_authenticate(request, user=user)
    return request


class AdminLanguagesContractTests(SimpleTestCase):
    def test_compiler_image_and_slug_mapping_use_mecha_prefix(self):
        self.assertEqual(compiler_slug_for_extension("py"), "python")
        self.assertEqual(compiler_slug_for_extension("omp.c"), "c-omp")
        self.assertEqual(compiler_slug_for_extension("mpi.cpp"), "cpp-omp-mpi")
        self.assertEqual(
            compiler_image_for_extension("py"), "mecha-runcodes/compiler-images-python"
        )
        self.assertIsNone(compiler_slug_for_extension("pdf"))
        self.assertIsNone(compiler_image_for_extension("pdf"))

    def test_compiler_and_java_distribution_presets_and_build_args(self):
        self.assertEqual(
            available_versions_for_slug("c"),
            ["gcc-14", "gcc-13", "gcc-12", "clang-19", "clang-18", "clang-17"],
        )
        self.assertEqual(
            available_versions_for_slug("cpp"),
            ["g++-14", "g++-13", "g++-12", "clang++-19", "clang++-18", "clang++-17"],
        )
        self.assertEqual(
            available_versions_for_slug("fortran"),
            [
                "gfortran-14",
                "gfortran-13",
                "gfortran-12",
                "flang-19",
                "flang-18",
                "flang-17",
            ],
        )
        self.assertEqual(validate_build_version("clang++-19"), "clang++-19")
        self.assertEqual(
            build_args_for_version("cpp", "clang++-19"), {"LANG_VERSION": "clang++-19"}
        )
        self.assertEqual(
            build_args_for_version("java", "graalvm-21"),
            {"JAVA_IMAGE": "ghcr.io/graalvm/jdk-community:21"},
        )
        self.assertEqual(
            build_args_for_version("java", "corretto-21"),
            {"JAVA_IMAGE": "amazoncorretto:21"},
        )
        self.assertEqual(
            build_args_for_version("c-omp", "clang-19+libomp"),
            {"COMPILER": "clang-19", "OMP_LIB": "libomp"},
        )
        self.assertEqual(
            build_args_for_version("cpp-omp-mpi", "clang++-19+mpich-4"),
            {"COMPILER": "clang++-19", "OMP_LIB": "libomp", "MPI_IMPL": "mpich"},
        )
        self.assertEqual(
            build_args_for_version("c-omp-mpi", "gcc-14+openmpi-5"),
            {"COMPILER": "gcc-14", "OMP_LIB": "libgomp", "MPI_IMPL": "openmpi"},
        )

    def test_parse_build_step_supports_podman_and_docker_buildkit(self):
        self.assertEqual(parse_build_step("STEP 3/6: RUN apt-get update"), (3, 6))
        self.assertEqual(parse_build_step("#7 [4/8] RUN pip install numpy"), (4, 8))
        self.assertIsNone(parse_build_step("Fetching package metadata..."))

    def test_get_lists_all_languages_with_progress_and_status(self):
        rows = [
            SimpleNamespace(id=1, name="Python 3", extension="py", available=True),
            SimpleNamespace(id=4, name="Haskell", extension="hs", available=False),
            SimpleNamespace(id=13, name="PDF", extension="pdf", available=True),
        ]
        with (
            patch(
                "apps.core.admin_languages.IsInstitutionAdmin.has_permission",
                return_value=True,
            ),
            patch(
                "apps.core.admin_languages.LegacyAllowedFile.objects.all"
            ) as mock_all,
            patch(
                "apps.core.admin_languages.list_installed_image_slugs",
                return_value={"python"},
            ),
            patch(
                "apps.core.admin_languages.latest_builds_by_slug",
                return_value={
                    "haskell": SimpleNamespace(
                        status="building",
                        progress=62,
                        stage="Compilando haskell (passo 3/5)",
                        error="",
                    )
                },
            ),
            patch(
                "apps.core.admin_languages.cached_versions_by_slug",
                return_value={},
            ),
        ):
            mock_all.return_value.order_by.return_value = rows
            resp = AdminLanguagesView.as_view()(
                _req("get", "/api/v1/administration/languages")
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data[0]["image_status"], "ready")
        self.assertEqual(resp.data[0]["build_progress"], 100)
        self.assertEqual(resp.data[1]["image_status"], "building")
        self.assertEqual(resp.data[1]["build_progress"], 62)
        self.assertIn("passo 3/5", resp.data[1]["build_stage"])
        self.assertEqual(resp.data[2]["image_status"], "not_required")
        self.assertEqual(resp.data[2]["build_progress"], 100)

    def test_patch_updates_available_flag(self):
        item = SimpleNamespace(
            id=4, name="Haskell", extension="hs", available=True, save=MagicMock()
        )
        with (
            patch(
                "apps.core.admin_languages.IsInstitutionAdmin.has_permission",
                return_value=True,
            ),
            patch("apps.core.admin_languages.get_object_or_404", return_value=item),
            patch(
                "apps.core.admin_languages.list_installed_image_slugs",
                return_value=set(),
            ),
            patch(
                "apps.core.admin_languages.latest_builds_by_slug",
                return_value={},
            ),
            patch(
                "apps.core.admin_languages.cached_versions_by_slug",
                return_value={},
            ),
        ):
            resp = AdminLanguageDetailView.as_view()(
                _req("patch", "/api/v1/administration/languages/4", {"available": False}),
                pk=4,
            )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(item.available)
        item.save.assert_called_once_with(update_fields=["available"])

    def test_patch_rejects_enabling_language_without_installed_image(self):
        item = SimpleNamespace(
            id=4, name="Haskell", extension="hs", available=False, save=MagicMock()
        )
        with (
            patch(
                "apps.core.admin_languages.IsInstitutionAdmin.has_permission",
                return_value=True,
            ),
            patch("apps.core.admin_languages.get_object_or_404", return_value=item),
            patch(
                "apps.core.admin_languages.list_installed_image_slugs",
                return_value=set(),
            ),
        ):
            resp = AdminLanguageDetailView.as_view()(
                _req("patch", "/api/v1/administration/languages/4", {"available": True}),
                pk=4,
            )
        self.assertEqual(resp.status_code, 400)
        item.save.assert_not_called()

    def test_bulk_updates_selected_ids(self):
        with (
            patch(
                "apps.core.admin_languages.IsInstitutionAdmin.has_permission",
                return_value=True,
            ),
            patch("apps.core.admin_languages.transaction.atomic"),
            patch(
                "apps.core.admin_languages.LegacyAllowedFile.objects.filter"
            ) as mock_filter,
        ):
            mock_filter.return_value.update.return_value = 2
            resp = AdminLanguagesBulkView.as_view()(
                _req(
                    "post",
                    "/api/v1/administration/languages/bulk",
                    {"ids": [4, 8], "available": False},
                )
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["updated"], 2)

    def test_build_endpoint_rejects_non_container_format_and_enqueues_valid_slug(self):
        pdf = SimpleNamespace(id=13, name="PDF", extension="pdf", available=True)
        py = SimpleNamespace(id=1, name="Python 3", extension="py", available=True)
        with (
            patch(
                "apps.core.admin_languages.IsInstitutionAdmin.has_permission",
                return_value=True,
            ),
            patch("apps.core.admin_languages.get_object_or_404", return_value=pdf),
        ):
            bad = AdminLanguageBuildView.as_view()(
                _req("post", "/api/v1/administration/languages/13/build"), pk=13
            )
        self.assertEqual(bad.status_code, 400)

        with (
            patch(
                "apps.core.admin_languages.IsInstitutionAdmin.has_permission",
                return_value=True,
            ),
            patch("apps.core.admin_languages.get_object_or_404", return_value=py),
            patch(
                "apps.core.admin_languages.start_image_build",
                return_value=SimpleNamespace(
                    slug="python",
                    version="3.12",
                    status="building",
                    progress=5,
                    stage="Iniciando build de python (3.12)…",
                    error="",
                ),
            ) as mock_start,
            patch(
                "apps.core.admin_languages.cached_versions_by_slug",
                return_value={},
            ),
        ):
            ok = AdminLanguageBuildView.as_view()(
                _req(
                    "post",
                    "/api/v1/administration/languages/1/build",
                    {"version": "3.12"},
                ),
                pk=1,
            )
        self.assertEqual(ok.status_code, 202)
        self.assertEqual(ok.data["image_status"], "building")
        self.assertEqual(ok.data["installed_version"], "3.12")
        self.assertIn("3.12", ok.data["available_versions"])
        mock_start.assert_called_once_with(
            "python", requested_by="admin@example.invalid", version="3.12"
        )

        with (
            patch(
                "apps.core.admin_languages.IsInstitutionAdmin.has_permission",
                return_value=True,
            ),
            patch("apps.core.admin_languages.get_object_or_404", return_value=py),
        ):
            bad_ver = AdminLanguageBuildView.as_view()(
                _req(
                    "post",
                    "/api/v1/administration/languages/1/build",
                    {"version": "3.12; rm -rf /"},
                ),
                pk=1,
            )
        self.assertEqual(bad_ver.status_code, 400)

    def test_refresh_versions_returns_updated_catalog(self):
        rows = [
            SimpleNamespace(id=103, name="Julia", extension="jl", available=False),
        ]
        with (
            patch(
                "apps.core.admin_languages.IsInstitutionAdmin.has_permission",
                return_value=True,
            ),
            patch(
                "apps.core.admin_languages.refresh_version_catalog",
                return_value=(["julia"], {}),
            ),
            patch(
                "apps.core.admin_languages.LegacyAllowedFile.objects.all"
            ) as mock_all,
            patch(
                "apps.core.admin_languages.list_installed_image_slugs",
                return_value=set(),
            ),
            patch(
                "apps.core.admin_languages.latest_builds_by_slug",
                return_value={},
            ),
            patch(
                "apps.core.admin_languages.cached_versions_by_slug",
                return_value={"julia": ["1.13", "1.12", "1.11"]},
            ),
        ):
            mock_all.return_value.order_by.return_value = rows
            resp = AdminLanguagesRefreshVersionsView.as_view()(
                _req("post", "/api/v1/administration/languages/refresh-versions")
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["updated_slugs"], ["julia"])
        self.assertEqual(
            resp.data["languages"][0]["available_versions"], ["1.13", "1.12", "1.11"]
        )
