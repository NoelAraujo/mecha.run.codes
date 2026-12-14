from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0005_exercise_zip_profile")]

    operations = [
        migrations.AlterField(
            model_name="exercisezipprofile",
            name="language",
            field=models.CharField(
                choices=[
                    ("c", "C"),
                    ("cpp", "C++"),
                    ("py", "Python"),
                    ("make", "Makefile"),
                    ("auto", "Detectar linguagem"),
                ],
                max_length=8,
            ),
        ),
        migrations.RunSQL(
            sql="""
                CREATE TABLE zip_submission_profiles (
                    submission_id integer PRIMARY KEY REFERENCES commits(id) ON DELETE CASCADE,
                    language varchar(8) NOT NULL,
                    entry_point varchar(255) NOT NULL DEFAULT '',
                    original_filename varchar(255) NOT NULL DEFAULT '',
                    image_reference text
                );

                INSERT INTO exercise_zip_profiles (exercise_id, language, entry_point)
                SELECT CASE WHEN e.ghost THEN e.real_id ELSE e.id END AS source_id,
                    CASE WHEN bool_or(lower(af.name) = 'makefile') THEN 'make'
                        ELSE 'auto' END,
                    ''
                FROM exercises e
                JOIN allowed_files_exercises ae ON ae.exercise_id = e.id
                JOIN allowed_files af ON af.id = ae.allowed_file_id
                WHERE lower(af.extension) = 'zip'
                    AND (NOT coalesce(e.ghost, false) OR e.real_id IS NOT NULL)
                    AND EXISTS (
                        SELECT 1 FROM exercises source
                        WHERE source.id = CASE WHEN e.ghost THEN e.real_id ELSE e.id END
                    )
                GROUP BY source_id
                ON CONFLICT (exercise_id) DO NOTHING;

                INSERT INTO zip_submission_profiles (submission_id, language, entry_point)
                SELECT c.id, profile.language, profile.entry_point
                FROM commits c
                JOIN exercises e ON e.id = c.exercise_id
                JOIN exercise_zip_profiles profile
                    ON profile.exercise_id = CASE WHEN e.ghost THEN e.real_id ELSE e.id END
                WHERE lower(c.aws_key) LIKE '%.zip';
            """,
            reverse_sql="DROP TABLE zip_submission_profiles;",
        ),
    ]
