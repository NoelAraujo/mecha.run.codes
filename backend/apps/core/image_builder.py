"""Compilação local e monitoramento de progresso das imagens do motor."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.conf import settings
from django.db import OperationalError, ProgrammingError, close_old_connections

from .models import CompilerImageBuild, CompilerVersionCatalog

DEFAULT_IMAGE_PREFIX = "mecha-runcodes/compiler-images"
DEFAULT_MONITOR_IMAGE = "mecha-runcodes/compiler-monitor:latest"

VERSION_PRESETS: dict[str, list[str]] = {
    "python": ["3.14", "3.13", "3.12", "3.11"],
    "c": ["gcc-14", "gcc-13", "gcc-12", "clang-19", "clang-18", "clang-17"],
    "c-omp": [
        "gcc-14+libgomp",
        "gcc-13+libgomp",
        "clang-19+libomp",
        "clang-18+libomp",
    ],
    "c-omp-mpi": [
        "gcc-14+openmpi-5",
        "gcc-14+mpich-4",
        "clang-19+openmpi-5",
        "clang-19+mpich-4",
    ],
    "cpp": ["g++-14", "g++-13", "g++-12", "clang++-19", "clang++-18", "clang++-17"],
    "cpp-omp": [
        "g++-14+libgomp",
        "g++-13+libgomp",
        "clang++-19+libomp",
        "clang++-18+libomp",
    ],
    "cpp-omp-mpi": [
        "g++-14+openmpi-5",
        "g++-14+mpich-4",
        "clang++-19+openmpi-5",
        "clang++-19+mpich-4",
    ],
    "fortran": [
        "gfortran-14",
        "gfortran-13",
        "gfortran-12",
        "flang-19",
        "flang-18",
        "flang-17",
    ],
    "java": [
        "temurin-25",
        "temurin-21",
        "temurin-17",
        "corretto-21",
        "semeru-21",
        "graalvm-21",
    ],
    "rust": ["slim", "1.85-slim", "1.82-slim", "1.79-slim"],
    "go": ["trixie", "1.24", "1.23", "1.22"],
    "octave": ["11.3.0", "10.2.0", "9.4.0"],
    "dotnet": ["10.0", "9.0", "8.0"],
    "julia": ["1.12", "1.11", "1.10"],
    "lua": ["lua5.4", "lua5.3", "lua5.2", "lua5.1"],
    "zig": ["44", "43", "42"],
    "r": ["r-base-4.5"],
    "haskell": ["ghc-9.6"],
    "pascal": ["fpc-3.2"],
    "portugol": ["portugol-2.6"],
    "prolog": ["swi-prolog-9.2"],
    "verilog": ["iverilog-latest"],
    "vhdl": ["ghdl-gcc-12.3"],
}
JAVA_IMAGE_BY_PRESET: dict[str, str] = {
    "temurin-25": "eclipse-temurin:25-jdk-noble",
    "temurin-21": "eclipse-temurin:21-jdk-noble",
    "temurin-17": "eclipse-temurin:17-jdk-noble",
    "corretto-21": "amazoncorretto:21",
    "semeru-21": "ibm-semeru-runtimes:open-21-jdk",
    "graalvm-21": "ghcr.io/graalvm/jdk-community:21",
}
_SAFE_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,39}$")


def build_args_for_version(slug: str, version: str) -> dict[str, str] | None:
    if not version:
        return None
    if slug == "java":
        return {"JAVA_IMAGE": JAVA_IMAGE_BY_PRESET.get(version, version)}
    if slug in ("c-omp", "cpp-omp"):
        compiler, _, omp_lib = version.rpartition("+")
        if not compiler:
            compiler = version
            omp_lib = "libomp" if compiler.startswith("clang") else "libgomp"
        return {"COMPILER": compiler, "OMP_LIB": omp_lib}
    if slug in ("c-omp-mpi", "cpp-omp-mpi"):
        compiler, _, mpi_tag = version.rpartition("+")
        if not compiler:
            compiler = version
            mpi_tag = "openmpi-5"
        omp_lib = "libomp" if compiler.startswith("clang") else "libgomp"
        mpi_impl = "mpich" if mpi_tag.startswith("mpich") else "openmpi"
        return {"COMPILER": compiler, "OMP_LIB": omp_lib, "MPI_IMPL": mpi_impl}
    return {"LANG_VERSION": version}


def cached_versions_by_slug() -> dict[str, list[str]]:
    try:
        return {
            row.slug: list(row.versions)
            for row in CompilerVersionCatalog.objects.all()
            if isinstance(row.versions, list) and row.versions
        }
    except (OperationalError, ProgrammingError):
        return {}


def available_versions_for_slug(
    slug: str | None, *, cached: dict[str, list[str]] | None = None
) -> list[str]:
    if not slug:
        return []
    if cached is not None and slug in cached:
        return list(cached[slug])
    return list(VERSION_PRESETS.get(slug, []))


def _semver_key(text: str) -> tuple[int, ...]:
    nums = [int(n) for n in re.findall(r"\d+", text)]
    return tuple(nums) if nums else (0,)


def _fetch_docker_hub_tags(repo: str, *, limit: int = 100) -> list[str]:
    url = (
        f"https://hub.docker.com/v2/repositories/{repo}/tags"
        f"?page_size={limit}&ordering=last_updated"
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"User-Agent": "mecha.run.codes/1.0"})
    with opener.open(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return [str(item["name"]) for item in data.get("results", []) if item.get("name")]


def _discover_upstream_versions(slug: str) -> list[str]:
    if slug == "python":
        tags = _fetch_docker_hub_tags("library/python")
        found = sorted(
            {
                m.group(1)
                for t in tags
                if (m := re.fullmatch(r"(3\.\d+)-slim-trixie", t))
            },
            key=_semver_key,
            reverse=True,
        )
        return found[:5]
    if slug == "julia":
        tags = _fetch_docker_hub_tags("library/julia")
        found = sorted(
            {
                m.group(1)
                for t in tags
                if (m := re.fullmatch(r"(\d+\.\d+)-trixie", t))
            },
            key=_semver_key,
            reverse=True,
        )
        return found[:5]
    if slug == "go":
        tags = _fetch_docker_hub_tags("library/golang")
        found = sorted(
            {m.group(1) for t in tags if (m := re.fullmatch(r"(1\.\d+)", t))},
            key=_semver_key,
            reverse=True,
        )
        return ["trixie", *found[:4]] if found else []
    if slug == "rust":
        tags = _fetch_docker_hub_tags("library/rust")
        found = sorted(
            {t for t in tags if re.fullmatch(r"1\.\d+-slim", t)},
            key=_semver_key,
            reverse=True,
        )
        return ["slim", *found[:4]] if found else []
    if slug == "octave":
        tags = _fetch_docker_hub_tags("gnuoctave/octave")
        found = sorted(
            {t for t in tags if re.fullmatch(r"\d+\.\d+\.\d+", t)},
            key=_semver_key,
            reverse=True,
        )
        return found[:5]
    if slug == "zig":
        tags = _fetch_docker_hub_tags("library/fedora")
        found = sorted(
            {t for t in tags if re.fullmatch(r"\d{2}", t) and int(t) >= 40},
            key=_semver_key,
            reverse=True,
        )
        return found[:4]
    if slug == "java":
        tags = _fetch_docker_hub_tags("library/eclipse-temurin")
        temurin = sorted(
            {
                int(m.group(1))
                for t in tags
                if (m := re.fullmatch(r"(\d+)-jdk-noble", t))
            },
            reverse=True,
        )
        result = [f"temurin-{v}" for v in temurin[:3]]
        result.extend(["corretto-21", "semeru-21", "graalvm-21"])
        return result
    return []


def refresh_version_catalog() -> tuple[list[str], dict[str, str]]:
    """Consulta registries públicos em paralelo e atualiza CompilerVersionCatalog."""
    slugs = ("python", "julia", "go", "rust", "octave", "zig", "java")
    updated: list[str] = []
    errors: dict[str, str] = {}

    def _job(slug: str):
        try:
            return slug, _discover_upstream_versions(slug), ""
        except (OSError, urllib.error.URLError, ValueError, KeyError) as exc:
            return slug, [], str(exc)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_job, slugs))

    previous = cached_versions_by_slug()
    for slug, versions, err in results:
        if err:
            errors[slug] = err
            continue
        if versions:
            merged = list(dict.fromkeys([*versions, *VERSION_PRESETS.get(slug, [])]))
            baseline = previous.get(slug) or VERSION_PRESETS.get(slug, [])
            if slug not in previous or merged != baseline:
                CompilerVersionCatalog.objects.update_or_create(
                    slug=slug, defaults={"versions": merged}
                )
            if merged != baseline:
                updated.append(slug)
    return updated, errors


def validate_build_version(version: str) -> str:
    cleaned = version.strip()
    if not cleaned:
        return ""
    if not _SAFE_VERSION_RE.match(cleaned):
        raise ValueError(
            "Versão inválida. Use apenas letras, números, ponto, traço ou sublinhado."
        )
    return cleaned

_PODMAN_STEP_RE = re.compile(r"STEP\s+(\d+)\s*/\s*(\d+)", re.IGNORECASE)
_DOCKER_STEP_RE = re.compile(r"#\d+\s+\[(\d+)\s*/\s*(\d+)\]")

_PREREQ_LOCK = threading.Lock()
_ACTIVE_SLUGS_LOCK = threading.Lock()
_ACTIVE_SLUGS: set[str] = set()


def image_prefix() -> str:
    return os.environ.get("RUNCODES_IMAGE_PREFIX", DEFAULT_IMAGE_PREFIX).rstrip("-/")


def monitor_image_tag() -> str:
    return os.environ.get("RUNCODES_MONITOR_IMAGE", DEFAULT_MONITOR_IMAGE)


def repo_root() -> Path:
    custom = os.environ.get("RUNCODES_REPO_ROOT", "").strip()
    if custom:
        return Path(custom)
    # settings.BASE_DIR is <repo>/backend
    return Path(settings.BASE_DIR).resolve().parent


def detect_container_engine() -> str | None:
    explicit = os.environ.get("RUNCODES_CONTAINER_ENGINE", "").strip()
    if explicit and shutil.which(explicit):
        return explicit
    for candidate in ("podman", "docker"):
        if shutil.which(candidate):
            return candidate
    return None


def parse_build_step(line: str) -> tuple[int, int] | None:
    match = _PODMAN_STEP_RE.search(line) or _DOCKER_STEP_RE.search(line)
    if not match:
        return None
    current, total = int(match.group(1)), int(match.group(2))
    if total <= 0 or current <= 0:
        return None
    return min(current, total), total


def _list_raw_images(engine: str) -> set[str]:
    try:
        proc = subprocess.run(
            [engine, "images", "--format", "{{.Repository}}:{{.Tag}}"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    if proc.returncode != 0:
        return set()
    return {line.strip() for line in proc.stdout.splitlines() if line.strip()}


def _has_image(raw_images: set[str], target: str) -> bool:
    return target in raw_images or f"localhost/{target}" in raw_images


def list_installed_image_slugs() -> set[str]:
    engine = detect_container_engine()
    if not engine:
        return set()
    prefix = f"{image_prefix()}-"
    installed: set[str] = set()
    for entry in _list_raw_images(engine):
        cleaned = entry.removeprefix("localhost/")
        if cleaned.startswith(prefix) and cleaned.endswith(":latest"):
            slug = cleaned[len(prefix) : -len(":latest")]
            if slug:
                installed.add(slug)
    return installed


def latest_builds_by_slug() -> dict[str, CompilerImageBuild]:
    try:
        return {b.slug: b for b in CompilerImageBuild.objects.all()}
    except (OperationalError, ProgrammingError):
        return {}


def _update_build(
    slug: str,
    *,
    status: str | None = None,
    progress: int | None = None,
    stage: str | None = None,
    error: str | None = None,
) -> None:
    fields: dict[str, object] = {}
    if status is not None:
        fields["status"] = status
    if progress is not None:
        fields["progress"] = max(0, min(100, int(progress)))
    if stage is not None:
        fields["stage"] = stage[:255]
    if error is not None:
        fields["error"] = error[:1500]
    if fields:
        CompilerImageBuild.objects.filter(slug=slug).update(**fields)


def _build_env() -> dict[str, str]:
    """Remove proxies apontando para loopback, inacessíveis dentro do build container."""
    env = dict(os.environ)
    for key in (
        "http_proxy",
        "https_proxy",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "all_proxy",
        "ALL_PROXY",
    ):
        val = env.get(key, "")
        if any(host in val for host in ("127.0.0.1", "localhost", "::1")):
            env.pop(key, None)
    return env


def _run_build_cmd(
    engine: str,
    tag: str,
    dockerfile: Path,
    context_dir: Path,
    slug: str,
    label: str,
    pct_start: int,
    pct_end: int,
    *,
    build_args: dict[str, str] | None = None,
) -> tuple[bool, str]:
    _update_build(slug, progress=pct_start, stage=f"Compilando {label}…")
    cmd = [engine, "build", "-t", tag, "-f", str(dockerfile)]
    for key, val in (build_args or {}).items():
        cmd.extend(["--build-arg", f"{key}={val}"])
    cmd.append(str(context_dir))
    tail: list[str] = []
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=_build_env(),
        )
    except OSError as exc:
        return False, str(exc)

    assert proc.stdout is not None
    for raw_line in proc.stdout:
        line = raw_line.strip()
        if not line:
            continue
        tail.append(line)
        if len(tail) > 15:
            tail.pop(0)
        step = parse_build_step(line)
        if step is not None:
            cur, total = step
            pct = pct_start + int((pct_end - pct_start) * (cur / total))
            _update_build(
                slug,
                progress=pct,
                stage=f"Compilando {label} (passo {cur}/{total})…",
            )
    proc.wait()
    if proc.returncode != 0:
        return False, "\n".join(tail[-5:]) or f"Código de saída {proc.returncode}"
    return True, ""


def _build_worker(slug: str, version: str = "") -> None:
    close_old_connections()
    try:
        engine = detect_container_engine()
        if not engine:
            _update_build(
                slug,
                status=CompilerImageBuild.Status.FAILED,
                progress=0,
                stage="Falha na compilação",
                error="Nenhum motor de containers (podman ou docker) encontrado no host.",
            )
            return

        root = repo_root()
        prefix = image_prefix()
        mon_tag = monitor_image_tag()
        base_tag = f"{prefix}-base:latest"
        lang_tag = f"{prefix}-{slug}:latest"
        lang_dir = root / "compiler-images" / slug
        lang_df = lang_dir / "Dockerfile"
        if not lang_df.is_file():
            _update_build(
                slug,
                status=CompilerImageBuild.Status.FAILED,
                progress=0,
                stage="Falha na compilação",
                error=f"Dockerfile não encontrado em {lang_df}.",
            )
            return

        with _PREREQ_LOCK:
            raw = _list_raw_images(engine)
            if not _has_image(raw, mon_tag):
                mon_dir = root / "compiler-monitor"
                ok, err = _run_build_cmd(
                    engine,
                    mon_tag,
                    mon_dir / "Dockerfile",
                    mon_dir,
                    slug,
                    "monitor",
                    5,
                    25,
                )
                if not ok:
                    _update_build(
                        slug,
                        status=CompilerImageBuild.Status.FAILED,
                        stage="Falha ao compilar monitor",
                        error=err,
                    )
                    return

            raw = _list_raw_images(engine)
            if not _has_image(raw, base_tag):
                base_dir = root / "compiler-images" / "base"
                ok, err = _run_build_cmd(
                    engine,
                    base_tag,
                    base_dir / "Dockerfile",
                    base_dir,
                    slug,
                    "base",
                    25,
                    40,
                )
                if not ok:
                    _update_build(
                        slug,
                        status=CompilerImageBuild.Status.FAILED,
                        stage="Falha ao compilar imagem base",
                        error=err,
                    )
                    return

        build_args = build_args_for_version(slug, version)
        label = f"{slug} ({version})" if version else slug
        ok, err = _run_build_cmd(
            engine,
            lang_tag,
            lang_df,
            lang_dir,
            slug,
            label,
            40,
            98,
            build_args=build_args,
        )
        if not ok:
            _update_build(
                slug,
                status=CompilerImageBuild.Status.FAILED,
                stage=f"Falha ao compilar {slug}",
                error=err,
            )
            return

        _update_build(
            slug,
            status=CompilerImageBuild.Status.READY,
            progress=100,
            stage="Pronta",
            error="",
        )
    finally:
        with _ACTIVE_SLUGS_LOCK:
            _ACTIVE_SLUGS.discard(slug)
        close_old_connections()


def start_image_build(
    slug: str, *, requested_by: str = "", version: str = ""
) -> CompilerImageBuild:
    clean_version = validate_build_version(version)
    with _ACTIVE_SLUGS_LOCK:
        already_running = slug in _ACTIVE_SLUGS
        if not already_running:
            _ACTIVE_SLUGS.add(slug)

    if already_running:
        existing = CompilerImageBuild.objects.filter(slug=slug).first()
        if existing is not None:
            return existing

    label = f"{slug} ({clean_version})" if clean_version else slug
    record, _ = CompilerImageBuild.objects.update_or_create(
        slug=slug,
        defaults={
            "version": clean_version,
            "status": CompilerImageBuild.Status.BUILDING,
            "progress": 2,
            "stage": f"Iniciando compilação de {label}…",
            "error": "",
            "requested_by": requested_by,
        },
    )
    thread = threading.Thread(
        target=_build_worker,
        args=(slug, clean_version),
        name=f"img-build-{slug}",
        daemon=True,
    )
    thread.start()
    return record
