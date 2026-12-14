from zipfile import ZipFile

from .submission_files import submission_filename


class ArchiveError(Exception):
    pass


def build_submission_archive(
    destination,
    root,
    records,
    *,
    max_bytes,
    original_names=None,
    start=0,
    append=False,
    skip_missing=False,
    on_item=None,
):
    """Add records to a ZIP, optionally resuming and reporting per item.

    ``on_item(index, record, error)`` is called after every record so a long
    export can publish progress.  With ``skip_missing`` an unavailable source
    is reported through ``error`` instead of aborting the whole export.
    """
    root = root.resolve()
    original_names = original_names or {}
    count = total = 0
    with ZipFile(destination, "a" if append else "w") as archive:
        for index, record in enumerate(records):
            if index < start:
                continue
            source = (root / record.aws_key).resolve()
            error = None
            if not source.is_relative_to(root) or not source.is_file():
                error = f"Arquivo da entrega {record.id} indisponível."
            else:
                total += source.stat().st_size
                if total > max_bytes:
                    raise ArchiveError(f"A exportação aceita até {max_bytes} bytes.")
                name = submission_filename(record.aws_key, record.id, original_names)
                archive.write(source, f"{record.id}/{name}")
                count += 1
            if on_item is not None:
                on_item(index, record, error)
            if error is not None and not skip_missing:
                raise ArchiveError(error)
    return count
