"""Promote ``users.id`` (BIGSERIAL) to primary key and migrate FKs to ``user_id``."""

from django.db import migrations, models

MIGRATE_LEGACY_USER_ID_SQL = """
ALTER TABLE users ADD COLUMN IF NOT EXISTS id BIGSERIAL NOT NULL;

ALTER TABLE alerts DROP CONSTRAINT IF EXISTS fk_alerts_users_email;
ALTER TABLE commits DROP CONSTRAINT IF EXISTS fk_commits_users_email;
ALTER TABLE enrollments DROP CONSTRAINT IF EXISTS fk_enrollments_users_email;
ALTER TABLE tickets DROP CONSTRAINT IF EXISTS fk_tickets_users_email;

ALTER TABLE users DROP CONSTRAINT IF EXISTS pk_users;
ALTER TABLE users ADD CONSTRAINT pk_users PRIMARY KEY (id);
ALTER TABLE users ADD CONSTRAINT users_email_unique UNIQUE (email);

ALTER TABLE enrollments ADD COLUMN IF NOT EXISTS user_id BIGINT;
UPDATE enrollments e SET user_id = u.id FROM users u WHERE e.user_email = u.email;
ALTER TABLE enrollments ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE enrollments DROP CONSTRAINT IF EXISTS unique_enrollments;
ALTER TABLE enrollments ADD CONSTRAINT unique_enrollments UNIQUE (offering_id, user_id);
ALTER TABLE enrollments ADD CONSTRAINT fk_enrollments_user_id
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS idx_enrollments_user_id ON enrollments (user_id);
ALTER TABLE enrollments DROP COLUMN IF EXISTS user_email;

ALTER TABLE commits ADD COLUMN IF NOT EXISTS user_id BIGINT;
UPDATE commits c SET user_id = u.id FROM users u WHERE c.user_email = u.email;
ALTER TABLE commits ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE commits ADD CONSTRAINT fk_commits_user_id
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS idx_commits_user_id ON commits (user_id);
ALTER TABLE commits DROP COLUMN IF EXISTS user_email;

ALTER TABLE alerts ADD COLUMN IF NOT EXISTS user_id BIGINT;
UPDATE alerts a SET user_id = u.id FROM users u WHERE a.user_email = u.email;
ALTER TABLE alerts ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE alerts ADD CONSTRAINT fk_alerts_user_id
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
ALTER TABLE alerts DROP COLUMN IF EXISTS user_email;

ALTER TABLE tickets ADD COLUMN IF NOT EXISTS user_id BIGINT;
UPDATE tickets t SET user_id = u.id FROM users u WHERE t.users_email = u.email;
ALTER TABLE tickets ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE tickets ADD CONSTRAINT fk_tickets_user_id
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
ALTER TABLE tickets DROP COLUMN IF EXISTS users_email;

ALTER TABLE exercises ADD COLUMN IF NOT EXISTS user_id BIGINT;
UPDATE exercises ex SET user_id = u.id FROM users u WHERE ex.user_email = u.email;
ALTER TABLE exercises ADD CONSTRAINT fk_exercises_user_id
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE exercises DROP COLUMN IF EXISTS user_email;
"""

MIGRATE_DJANGO_TOKENS_SQL = """
ALTER TABLE api_tokens ADD COLUMN IF NOT EXISTS user_id BIGINT;
UPDATE api_tokens t SET user_id = u.id FROM users u WHERE t.user_email = u.email;
DELETE FROM api_tokens WHERE user_id IS NULL;
ALTER TABLE api_tokens ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE api_tokens ADD CONSTRAINT api_tokens_user_id_fk FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
DROP INDEX IF EXISTS api_tokens_user_em_40b0e7_idx;
ALTER TABLE api_tokens DROP COLUMN IF EXISTS user_email;
CREATE INDEX IF NOT EXISTS api_tokens_user_id_rev_idx ON api_tokens (user_id, revoked_at);

ALTER TABLE cli_auth_codes ADD COLUMN IF NOT EXISTS user_id BIGINT;
UPDATE cli_auth_codes c SET user_id = u.id FROM users u WHERE c.user_email = u.email;
DELETE FROM cli_auth_codes WHERE user_id IS NULL;
ALTER TABLE cli_auth_codes ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE cli_auth_codes ADD CONSTRAINT cli_auth_codes_user_id_fk FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
ALTER TABLE cli_auth_codes DROP COLUMN IF EXISTS user_email;
CREATE INDEX IF NOT EXISTS cli_auth_codes_user_id_idx ON cli_auth_codes (user_id);
"""


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0021_api_tokens_and_action_plans"),
    ]

    operations = [
        migrations.RunSQL(MIGRATE_LEGACY_USER_ID_SQL, migrations.RunSQL.noop),
        migrations.RunSQL(MIGRATE_DJANGO_TOKENS_SQL, migrations.RunSQL.noop),
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.RemoveIndex(
                    model_name="apitoken",
                    name="api_tokens_user_em_40b0e7_idx",
                ),
                migrations.RemoveField(
                    model_name="apitoken",
                    name="user_email",
                ),
                migrations.RemoveField(
                    model_name="cliauthcode",
                    name="user_email",
                ),
                migrations.AddField(
                    model_name="apitoken",
                    name="user",
                    field=models.ForeignKey(
                        db_column="user_id",
                        on_delete=models.deletion.CASCADE,
                        to="core.legacyuser",
                    ),
                ),
                migrations.AddField(
                    model_name="cliauthcode",
                    name="user",
                    field=models.ForeignKey(
                        db_column="user_id",
                        on_delete=models.deletion.CASCADE,
                        to="core.legacyuser",
                    ),
                ),
                migrations.AddIndex(
                    model_name="apitoken",
                    index=models.Index(
                        fields=["user", "revoked_at"],
                        name="api_tokens_user_id_rev_idx",
                    ),
                ),
            ],
        ),
    ]
