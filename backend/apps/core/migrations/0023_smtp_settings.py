from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0022_user_surrogate_pk_and_user_id"),
    ]

    operations = [
        migrations.CreateModel(
            name="SmtpSettings",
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
                ("enabled", models.BooleanField(default=True)),
                ("host", models.CharField(blank=True, default="", max_length=255)),
                ("port", models.PositiveIntegerField(default=587)),
                ("username", models.CharField(blank=True, default="", max_length=255)),
                ("password_encrypted", models.TextField(blank=True, default="")),
                ("use_tls", models.BooleanField(default=True)),
                ("use_ssl", models.BooleanField(default=False)),
                (
                    "from_email",
                    models.CharField(blank=True, default="", max_length=255),
                ),
                ("timeout", models.PositiveIntegerField(default=15)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("updated_by", models.EmailField(blank=True, default="", max_length=254)),
            ],
            options={
                "db_table": "smtp_settings",
            },
        ),
    ]
