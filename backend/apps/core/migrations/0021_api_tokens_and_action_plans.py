from uuid import uuid4

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0020_exercise_case_weight"),
    ]

    operations = [
        migrations.CreateModel(
            name="ApiToken",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("user_email", models.EmailField(db_index=True, max_length=254)),
                ("name", models.CharField(max_length=120)),
                ("prefix", models.CharField(db_index=True, max_length=16)),
                ("token_hash", models.CharField(max_length=64, unique=True)),
                ("scopes", models.JSONField(default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("last_used_at", models.DateTimeField(blank=True, null=True)),
                ("expires_at", models.DateTimeField(blank=True, null=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "api_tokens",
                "indexes": [
                    models.Index(
                        fields=["user_email", "revoked_at"],
                        name="api_tokens_user_em_40b0e7_idx",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="CliAuthCode",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("code_hash", models.CharField(max_length=64, unique=True)),
                ("user_email", models.EmailField(max_length=254)),
                ("label", models.CharField(default="CLI", max_length=120)),
                ("scopes", models.JSONField(default=list)),
                ("code_challenge", models.CharField(max_length=128)),
                ("redirect_uri", models.CharField(max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField()),
                ("used_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"db_table": "cli_auth_codes"},
        ),
        migrations.CreateModel(
            name="ActionPlan",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("publish_list", "Publicar lista"),
                            ("update_deadline", "Alterar prazo"),
                            ("bulk_regrade", "Recorreção em lote"),
                        ],
                        max_length=24,
                    ),
                ),
                ("target_id", models.PositiveIntegerField()),
                ("payload", models.JSONField(default=dict)),
                ("summary", models.JSONField(default=dict)),
                (
                    "expected_revision",
                    models.PositiveIntegerField(blank=True, null=True),
                ),
                ("created_by", models.EmailField(max_length=254)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField()),
                (
                    "approved_by",
                    models.EmailField(blank=True, default="", max_length=254),
                ),
                ("executed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pendente"),
                            ("executed", "Executado"),
                            ("expired", "Expirado"),
                            ("invalidated", "Invalidado"),
                        ],
                        default="pending",
                        max_length=16,
                    ),
                ),
                (
                    "offering",
                    models.ForeignKey(
                        on_delete=models.deletion.DO_NOTHING,
                        to="core.legacyoffering",
                    ),
                ),
            ],
            options={
                "db_table": "action_plans",
                "indexes": [
                    models.Index(
                        fields=["offering", "status", "-created_at"],
                        name="action_plan_offerin_f7be9f_idx",
                    )
                ],
            },
        ),
    ]
