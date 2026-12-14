from django.db import migrations


def add_octave_format(apps, schema_editor):
    connection = schema_editor.connection
    if "allowed_files" not in connection.introspection.table_names():
        return
    allowed = apps.get_model("core", "LegacyAllowedFile").objects.using(
        connection.alias
    )
    if allowed.filter(extension__iexact="m").exists():
        return
    with connection.cursor() as cursor:
        cursor.execute("LOCK TABLE allowed_files IN SHARE ROW EXCLUSIVE MODE")
        cursor.execute(
            "SELECT setval('allowed_files_id_seq', GREATEST("
            "(SELECT last_value FROM allowed_files_id_seq), "
            "COALESCE((SELECT MAX(id) FROM allowed_files), 0)))"
        )
    allowed.create(
        extension="m",
        name="Octave (MATLAB)",
        compilable=False,
        compile_command="",
        run_command="",
        available=True,
    )


class Migration(migrations.Migration):
    dependencies = [("core", "0017_homologated_formats")]
    operations = [migrations.RunPython(add_octave_format, migrations.RunPython.noop)]
