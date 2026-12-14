from pathlib import PurePosixPath

from django.db import connection


def original_zip_names(submission_ids):
    if not submission_ids:
        return {}
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT submission_id, original_filename FROM zip_submission_profiles
               WHERE submission_id = ANY(%s) AND original_filename != ''""",
            [submission_ids],
        )
        return dict(cursor.fetchall())


def submission_filename(stored_path, receipt, original_names):
    basename = PurePosixPath(stored_path).name
    if not basename.lower().endswith(".zip"):
        return basename
    name = original_names.get(receipt, "").replace("\\", "/").rsplit("/", 1)[-1]
    if name and not any(ord(character) < 32 for character in name):
        return name
    return f"entrega-{receipt}.zip" if stored_path.startswith("web/") else basename
