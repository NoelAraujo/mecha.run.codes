import io
import stat
import unicodedata
import zipfile

import pytest

from apps.core.zip_projects import ZipLimits, ZipRejected, inspect_zip

LIMITS = ZipLimits(compressed=10_000, expanded=2_000, entries=6, depth=3)


def build(files, symlinks=(), **options):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", **options) as bundle:
        for name, text in files.items():
            bundle.writestr(
                zipfile.ZipInfo(name), text, compress_type=bundle.compression
            )
        for name in symlinks:
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            bundle.writestr(info, "target")
    return io.BytesIO(buffer.getvalue())


def reject(archive, **kwargs):
    with pytest.raises(ZipRejected) as error:
        inspect_zip(archive, "c", limits=kwargs.pop("limits", LIMITS), **kwargs)
    return str(error.value)


def test_describes_tree_and_drops_a_single_wrapper_folder():
    project = inspect_zip(
        build({"proj/main.c": "int main(){}", "proj/lib/a.c": "", "__MACOSX/x": ""}),
        "c",
        limits=LIMITS,
    )
    assert project.root == "proj/"
    assert [item.path for item in project.files] == ["lib/a.c", "main.c"]
    assert project.sources == ["lib/a.c", "main.c"]


def test_interpreted_project_needs_an_entry_point():
    archive = build({"a.py": "", "b.py": ""})
    with pytest.raises(ZipRejected, match="ponto de entrada"):
        inspect_zip(archive, "py", limits=LIMITS)
    project = inspect_zip(archive, "py", entry_point="b.py", limits=LIMITS)
    assert project.sources == ["b.py"]


def test_missing_configured_entry_point_is_named():
    with pytest.raises(ZipRejected, match="start.py"):
        inspect_zip(build({"a.py": ""}), "py", entry_point="start.py", limits=LIMITS)


def test_project_without_sources_of_the_profile_language_is_rejected():
    assert "código" in reject(build({"notes.txt": "x"}))


@pytest.mark.parametrize(
    "name", ["../evil.c", "/abs/evil.c", "a/../../evil.c", "a\\..\\evil.c", "c:/x.c"]
)
def test_paths_that_escape_the_workspace_are_rejected(name):
    assert "caminho" in reject(build({name: "x"})).lower()


def test_links_and_special_entries_are_rejected():
    assert "link" in reject(build({"a.c": ""}, symlinks=["b.c"])).lower()


def test_duplicate_names_after_normalization_are_rejected():
    archive = build({"Main.c": "a", "main.c": "b"})
    assert "duplicado" in reject(archive).lower()


def test_names_that_break_compilation_are_named():
    assert "my file.c" in reject(build({"my file.c": ""}))


def test_limits_are_enforced_on_real_bytes_not_declared_sizes():
    big = build({"a.c": "x" * 5_000}, compression=zipfile.ZIP_DEFLATED)
    assert "descompactado" in reject(big)
    assert "arquivos" in reject(build({f"f{i}.c": "" for i in range(7)}))
    assert "pastas" in reject(build({"a/b/c/d/e.c": ""}))
    assert "compactado" in reject(
        build({"a.c": "x" * 20_000}), limits=ZipLimits(100, 10**6, 6, 3)
    )


def test_encrypted_and_corrupt_archives_are_rejected():
    assert "ZIP" in reject(io.BytesIO(b"not a zip"))
    archive = build({"a.c": "hello"}).getvalue()
    corrupt = io.BytesIO(archive.replace(b"hello", b"jello"))
    assert "ZIP" in reject(corrupt)


def test_make_profile_requires_a_makefile_at_the_root():
    with pytest.raises(ZipRejected, match="Makefile"):
        inspect_zip(build({"p/main.c": ""}), "make", limits=LIMITS)
    project = inspect_zip(
        build({"p/Makefile": "all:", "p/a.c": ""}), "make", limits=LIMITS
    )
    assert project.sources == []


def test_macos_decomposed_accents_are_accepted_and_shown_composed():
    name = unicodedata.normalize("NFD", "funções/ação.c")
    project = inspect_zip(build({name: "x", "main.c": "y"}), "c", limits=LIMITS)
    assert project.sources == ["funções/ação.c", "main.c"]
    assert unicodedata.is_normalized("NFC", project.sources[0])


def test_composed_and_decomposed_spellings_of_one_name_collide():
    archive = build({"ação.c": "a", unicodedata.normalize("NFD", "ação.c"): "b"})
    assert "duplicado" in reject(archive).lower()


def test_windows_backslash_separators_are_read_as_folders():
    project = inspect_zip(
        build({"proj\\src\\main.c": "x", "proj\\src\\util.c": "y"}), "c", limits=LIMITS
    )
    assert project.root == "proj/"
    assert project.sources == ["src/main.c", "src/util.c"]


def test_backslash_traversal_is_still_rejected():
    assert "caminho" in reject(build({"a\\..\\..\\evil.c": "x"})).lower()


def test_makefile_profile_is_explicit():
    with pytest.raises(ZipRejected, match="Makefile"):
        inspect_zip(build({"Makefile": "all:", "main.c": ""}), "c", limits=LIMITS)
    assert inspect_zip(build({"Makefile": "all:"}), "make", limits=LIMITS).sources == []


def test_legacy_automatic_profile_detects_the_language():
    archive = build({"main.c": "", "other.c": "", "support.py": ""})
    assert inspect_zip(archive, "auto", limits=LIMITS).sources == ["main.c", "other.c"]


def test_legacy_automatic_profile_does_not_enable_makefile():
    with pytest.raises(ZipRejected, match="Makefile"):
        inspect_zip(build({"Makefile": "all:", "main.c": ""}), "auto", limits=LIMITS)


def test_unsupported_java_profile_rejects_with_a_clear_message():
    with pytest.raises(ZipRejected, match="linguagem"):
        inspect_zip(build({"Main.java": "class Main {}"}), "java", limits=LIMITS)


def legacy_zip(encoded_name):
    return io.BytesIO(
        build({"x" * len(encoded_name): ""})
        .getvalue()
        .replace(b"x" * len(encoded_name), encoded_name)
    )


def test_legacy_cp437_preserves_cedilla():
    project = inspect_zip(legacy_zip("peça.c".encode("cp437")), "c", limits=LIMITS)
    assert project.sources == ["peça.c"]


def test_legacy_cp850_name_rejected_with_utf8_guidance():
    with pytest.raises(ZipRejected, match="UTF-8"):
        inspect_zip(legacy_zip("ação.c".encode("cp850")), "c", limits=LIMITS)
