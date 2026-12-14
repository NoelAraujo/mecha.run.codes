from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0019_exercise_submission_limit"),
    ]

    operations = [
        migrations.CreateModel(
            name="ExerciseCaseWeight",
            fields=[
                (
                    "exercise_case",
                    models.OneToOneField(
                        on_delete=models.deletion.CASCADE,
                        primary_key=True,
                        related_name="case_weight",
                        serialize=False,
                        to="core.legacyexercisecase",
                    ),
                ),
                ("weight", models.PositiveIntegerField()),
            ],
            options={
                "db_table": "exercise_case_weights",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("weight__gte", 0), ("weight__lte", 100)),
                        name="exercise_case_weight_range",
                    )
                ],
            },
        ),
    ]
