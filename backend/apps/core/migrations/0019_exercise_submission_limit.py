import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0018_octave_format"),
    ]

    operations = [
        migrations.CreateModel(
            name="ExerciseSubmissionLimit",
            fields=[
                (
                    "exercise",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="submission_limit",
                        serialize=False,
                        to="core.legacyexercise",
                    ),
                ),
                ("max_submissions", models.PositiveIntegerField()),
            ],
            options={
                "db_table": "exercise_submission_limits",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(max_submissions__gte=1),
                        name="exercise_submission_limit_positive",
                    )
                ],
            },
        ),
    ]
