from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from apps.core.teaching_archives import ArchiveError, build_submission_archive


def test_archive_preserves_sources_and_enforces_byte_limit(tmp_path):
    (tmp_path / "source.py").write_bytes(b"print(1)")
    submissions = [SimpleNamespace(id=7, aws_key="source.py")]
    storage = BytesIO()

    assert build_submission_archive(storage, tmp_path, submissions, max_bytes=8) == 1
    with ZipFile(storage) as archive:
        assert archive.read("7/source.py") == b"print(1)"

    with pytest.raises(ArchiveError, match="7 bytes"):
        build_submission_archive(BytesIO(), tmp_path, submissions, max_bytes=7)


def test_archive_reports_missing_submission(tmp_path):
    submissions = [SimpleNamespace(id=7, aws_key="missing.py")]

    with pytest.raises(ArchiveError, match="entrega 7"):
        build_submission_archive(BytesIO(), tmp_path, submissions, max_bytes=8)


def test_regrade_batches_keep_progress_and_collect_only_skipped_ids(monkeypatch):
    from apps.core import teaching_jobs

    job = SimpleNamespace(
        exercise_id=7,
        work_ids=[10, 20, 30],
        skipped_submissions=[],
        processed=0,
        skipped=0,
        total=3,
    )
    monkeypatch.setattr(teaching_jobs, "REGRADE_CHUNK_SIZE", 2, raising=False)
    calls = []

    def reset(exercise_id, ids):
        calls.append((exercise_id, ids))
        return [item for item in ids if item != 20]

    monkeypatch.setattr(teaching_jobs, "reset_submissions", reset)
    assert teaching_jobs.regrade(job) is False
    assert (job.processed, job.skipped, job.skipped_submissions) == (1, 1, [20])
    assert teaching_jobs.regrade(job) is True
    assert (job.processed, job.skipped, job.skipped_submissions) == (2, 1, [20])
    assert calls == [(7, [10, 20]), (7, [30])]


def test_archive_resumes_after_the_processed_prefix_and_reports_missing_items(tmp_path):
    from zipfile import ZipFile

    from apps.core.teaching_archives import build_submission_archive

    for name in ("a.py", "b.py", "c.py"):
        (tmp_path / name).write_bytes(name.encode())
    records = [
        SimpleNamespace(id=1, aws_key="a.py"),
        SimpleNamespace(id=2, aws_key="missing.py"),
        SimpleNamespace(id=3, aws_key="c.py"),
    ]
    archive = tmp_path / "export.zip"
    (tmp_path / "a.py").unlink()  # simulate an already archived prefix
    seen = []

    built = build_submission_archive(
        archive,
        tmp_path,
        records,
        max_bytes=1000,
        start=1,
        skip_missing=True,
        on_item=lambda index, record, error: seen.append((index, record.id, error)),
    )

    assert built == 1
    assert [item[0] for item in seen] == [1, 2]
    assert seen[0][2] == "Arquivo da entrega 2 indisponível."
    with ZipFile(archive) as bundle:
        assert bundle.namelist() == ["3/c.py"]


def test_archive_can_append_on_a_resumed_export(tmp_path):
    from zipfile import ZipFile

    from apps.core.teaching_archives import build_submission_archive

    (tmp_path / "a.py").write_bytes(b"a")
    (tmp_path / "b.py").write_bytes(b"b")
    records = [
        SimpleNamespace(id=1, aws_key="a.py"),
        SimpleNamespace(id=2, aws_key="b.py"),
    ]
    archive = tmp_path / "export.zip"
    assert build_submission_archive(archive, tmp_path, records[:1], max_bytes=1000) == 1
    assert (
        build_submission_archive(
            archive, tmp_path, records, max_bytes=1000, start=1, append=True
        )
        == 1
    )
    with ZipFile(archive) as bundle:
        assert bundle.namelist() == ["1/a.py", "2/b.py"]


def test_non_regrade_jobs_are_retryable_after_a_failure():
    from apps.core.models import TeachingJob
    from apps.core.teaching_jobs import JobData

    failed = SimpleNamespace(
        id=1,
        kind=TeachingJob.Kind.EXPORT,
        status=TeachingJob.Status.FAILED,
        retry_job_id=None,
    )
    queued = SimpleNamespace(
        id=2,
        kind=TeachingJob.Kind.IMPORT,
        status=TeachingJob.Status.QUEUED,
        retry_job_id=None,
    )
    assert JobData().get_retryable(failed) is True
    assert JobData().get_retryable(queued) is False


def test_csv_import_reports_bad_rows_and_resumes(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from pathlib import Path

    from apps.core import teaching_jobs

    source = tmp_path / "cases.csv"
    source.write_text("input,output,seconds,output_type\n1,2,3,1\n3,,0,1\n5,6,3,1\n")
    created = []

    class Manager:
        def create(self, **values):
            created.append(values)
            return SimpleNamespace(pk=len(created))

    class FakeCase:
        objects = Manager()

    class Changes:
        def write(self, *_args, **_kwargs):
            return None

    job = SimpleNamespace(
        source_key="cases.csv",
        processed=0,
        item_errors=[],
        exercise=SimpleNamespace(),
        save=lambda **_kwargs: None,
    )
    monkeypatch.setattr(teaching_jobs, "import_path", lambda _key: source)
    monkeypatch.setattr(teaching_jobs, "LegacyExerciseCase", FakeCase)
    monkeypatch.setattr(
        teaching_jobs, "asset_transaction", lambda: nullcontext(Changes())
    )
    monkeypatch.setattr(teaching_jobs, "case_root", lambda pk: Path(tmp_path / str(pk)))
    monkeypatch.setattr(
        teaching_jobs, "contained", lambda root, name: Path(root) / name
    )

    assert teaching_jobs.import_cases(job) is True
    assert job.processed == 3
    assert len(created) == 2
    assert len(job.item_errors) == 1
    assert job.item_errors[0]["row"] == 3
    assert "seconds" in job.item_errors[0]["message"]

    # Retrying skips the rows already attempted.
    job.processed = 2
    job.item_errors = []
    teaching_jobs.import_cases(job)
    assert len(created) == 3
    assert job.processed == 3
