from hashlib import file_digest
from os import walk
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile

from django.core.management.base import CommandError

ARCHIVES = ("commits", "cases", "files", "outputfiles")


def safe_key(key):
    if not key or any(part in {"", ".", ".."} for part in key.split("/")):
        raise CommandError("Chave de arquivo inválida no acervo.")
    return Path(key)


def archive_file(root, relative):
    path = root
    for part in relative.parts:
        path /= part
        if path.is_symlink():
            raise CommandError(f"Link simbólico no acervo: {relative}")
    return path


def inventory(root):
    def raise_walk_error(error):
        raise error

    for category in ARCHIVES:
        folder = archive_file(root, Path(category))
        if not folder.exists():
            continue
        if not folder.is_dir():
            raise CommandError(f"Diretório de categoria inválido: {category}")
        for directory, dirs, files in walk(folder, onerror=raise_walk_error):
            directory = Path(directory)
            for name in dirs + files:
                relative = (directory / name).relative_to(root)
                archive_file(root, relative)
            if directory == folder and category == "files" and "tmp" in dirs:
                dirs.remove("tmp")
            for name in files:
                path = directory / name
                if not path.is_file():
                    raise CommandError(f"Arquivo irregular: {path.relative_to(root)}")
                yield path.relative_to(root)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verify_file(path, checksum, relative):
    if not path.is_file() or digest(path) != checksum:
        raise CommandError(f"Divergência no destino: {relative}")


def copy_file(source, target, checksum, relative):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        stage = Path(stream.name)
        try:
            with source.open("rb") as original:
                copyfileobj(original, stream)
            stream.flush()
            verify_file(stage, checksum, relative)
            try:
                target.hardlink_to(stage)
            except FileExistsError:
                verify_file(target, checksum, relative)
                return False
        finally:
            stage.unlink(missing_ok=True)
    return True


def migrate_archive(source, target, references, *, mode):
    source, target = source.resolve(), target.resolve()
    if source.is_relative_to(target) or target.is_relative_to(source):
        raise CommandError("Use raízes de origem e destino independentes.")
    if not source.is_dir():
        raise CommandError("O diretório de origem está indisponível.")
    if target.exists() and not target.is_dir():
        raise CommandError("O destino precisa ser um diretório.")
    report = {
        "files": 0,
        "bytes": 0,
        "references": 0,
        "identical": 0,
        "pending": 0,
        "copied": 0,
    }
    for key in references:
        relative = safe_key(key)
        if not archive_file(source, relative).is_file():
            raise CommandError(f"Referência sem arquivo: {relative}")
        report["references"] += 1

    # Check the entire snapshot before publishing any file.
    for relative in inventory(source):
        original = source / relative
        destination = archive_file(target, relative)
        report["files"] += 1
        report["bytes"] += original.stat().st_size
        if destination.exists():
            verify_file(destination, digest(original), relative)
            report["identical"] += 1
        elif mode == "verify":
            raise CommandError(f"Arquivo ausente no destino: {relative}")
        else:
            report["pending"] += 1

    if mode == "apply" and report["pending"]:
        for relative in inventory(source):
            original = source / relative
            destination = archive_file(target, relative)
            checksum = digest(original)
            if destination.exists():
                verify_file(destination, checksum, relative)
            elif copy_file(original, destination, checksum, relative):
                report["copied"] += 1
        report["pending"] -= report["copied"]
    return report
