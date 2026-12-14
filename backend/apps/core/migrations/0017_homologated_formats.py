from django.db import migrations


def add_homologated_formats(apps, schema_editor):
    connection = schema_editor.connection
    if "allowed_files" not in connection.introspection.table_names():
        return
    allowed = apps.get_model("core", "LegacyAllowedFile").objects.using(
        connection.alias
    )
    with connection.cursor() as cursor:
        cursor.execute("LOCK TABLE allowed_files IN SHARE ROW EXCLUSIVE MODE")
        # The legacy seed inserts explicit IDs into a sequence-backed table.
        cursor.execute(
            "SELECT setval('allowed_files_id_seq', GREATEST("
            "(SELECT last_value FROM allowed_files_id_seq), "
            "COALESCE((SELECT MAX(id) FROM allowed_files), 0)))"
        )
    for extension, name, compilable in (
        ("h", "Cabeçalho C", True),
        ("f90", "Fortran 90", True),
        ("jl", "Julia", False),
    ):
        if not allowed.filter(extension__iexact=extension).exists():
            allowed.create(
                extension=extension,
                name=name,
                compilable=compilable,
                compile_command="",
                run_command="",
                available=True,
            )


class Migration(migrations.Migration):
    dependencies = [("core", "0016_exercise_prompt_review")]
    # Keep the catalog rows on rollback so exercises retain their format IDs.
    operations = [
        migrations.RunPython(add_homologated_formats, migrations.RunPython.noop)
    ]
