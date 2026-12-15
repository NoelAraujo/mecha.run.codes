from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0023_smtp_settings"),
    ]

    operations = [
        migrations.CreateModel(
            name="CompilerImageBuild",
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
                ("slug", models.CharField(max_length=64, unique=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("queued", "Na fila"),
                            ("building", "Compilando"),
                            ("ready", "Pronta"),
                            ("failed", "Falhou"),
                        ],
                        default="queued",
                        max_length=16,
                    ),
                ),
                ("progress", models.PositiveSmallIntegerField(default=0)),
                ("stage", models.CharField(blank=True, default="", max_length=255)),
                ("error", models.TextField(blank=True, default="")),
                (
                    "requested_by",
                    models.EmailField(blank=True, default="", max_length=254),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "compiler_image_builds",
            },
        ),
    ]
