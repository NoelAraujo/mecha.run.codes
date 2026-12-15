from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0025_compiler_image_build_version"),
    ]

    operations = [
        migrations.CreateModel(
            name="CompilerVersionCatalog",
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
                ("versions", models.JSONField(default=list)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "compiler_version_catalog",
            },
        ),
    ]
