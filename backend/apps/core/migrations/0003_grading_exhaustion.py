from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("core", "0002_grading_lease")]
    operations = [
        migrations.RunSQL(
            """ALTER TABLE commits ADD COLUMN grading_exhausted_at timestamptz;
            CREATE INDEX commits_grading_exhausted
                ON commits (grading_exhausted_at) WHERE grading_exhausted_at IS NOT NULL;
            """,
            reverse_sql="""
            DROP INDEX commits_grading_exhausted;
            ALTER TABLE commits DROP COLUMN grading_exhausted_at;
            """,
        ),
    ]
