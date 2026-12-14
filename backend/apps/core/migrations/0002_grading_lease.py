from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("core", "0001_legacy_contract")]
    operations = [
        migrations.RunSQL(
            """
            ALTER TABLE commits ADD COLUMN grading_lease uuid,
                ADD COLUMN grading_expires_at timestamptz,
                ADD COLUMN grading_attempts integer NOT NULL DEFAULT 0;
            CREATE INDEX commits_grading_expiration
                ON commits (grading_expires_at) WHERE grading_lease IS NOT NULL;
            CREATE INDEX commits_pending_order
                ON commits (commit_time, id) WHERE status = 0;
            """,
            reverse_sql="""
            DROP INDEX commits_pending_order;
            DROP INDEX commits_grading_expiration;
            ALTER TABLE commits DROP COLUMN grading_lease,
                DROP COLUMN grading_expires_at, DROP COLUMN grading_attempts;
            """,
        ),
    ]
