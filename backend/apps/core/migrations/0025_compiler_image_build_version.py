from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0024_compiler_image_builds"),
    ]

    operations = [
        migrations.AddField(
            model_name="compilerimagebuild",
            name="version",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
    ]
