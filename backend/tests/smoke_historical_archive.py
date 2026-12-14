"""Run in the isolated historical-archive Compose rehearsal."""

import json
import os
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection, transaction
from django.test import Client, override_settings

from apps.core.models import ExerciseZipProfile

SOURCE = Path("/storage/commits/archive-source")
TARGET = Path("/storage/commits/archive-target")
OWNER = "historical-owner@example.invalid"
OUTSIDE = "historical-outsider@example.invalid"
SCORES = ("4.00", "7.50", "10.00")
STAMP = "2020-02-01"


def seed():
    def insert(cursor, statement, params=()):
        cursor.execute(statement, params)
        return cursor.fetchone()[0]

    with transaction.atomic(), connection.cursor() as cursor:
        for email in (OWNER, OUTSIDE):
            get_user_model().objects.create_user(username=email, email=email)
            cursor.execute(
                "INSERT INTO users(email,name,password,type,confirmed) VALUES (%s,%s,'unused',0,true)",
                [email, email],
            )
        institution = insert(
            cursor,
            "INSERT INTO universities(abbreviation,name) VALUES ('ARCH','Archive') RETURNING id",
        )
        course = insert(
            cursor,
            "INSERT INTO courses(code,title,university_id) VALUES ('ARCH','Archive',%s) RETURNING id",
            [institution],
        )
        offering = insert(
            cursor,
            "INSERT INTO offerings(course_id,year,term,end_date) VALUES (%s,2020,1,'2020-06-30') RETURNING id",
            [course],
        )
        cursor.execute(
            "INSERT INTO enrollments(offering_id,user_email,role) VALUES (%s,%s,0)",
            [offering, OWNER],
        )
        exercise = insert(
            cursor,
            "INSERT INTO exercises(offering_id,title,user_email,open_date,deadline) VALUES (%s,'Archive',%s,'2020-01-01','2020-03-01') RETURNING id",
            [offering, OWNER],
        )
        make_exercise = insert(
            cursor,
            "INSERT INTO exercises(offering_id,title,user_email,open_date,deadline) VALUES (%s,'Make',%s,'2020-01-01','2020-03-01') RETURNING id",
            [offering, OWNER],
        )
        cursor.executemany(
            "INSERT INTO allowed_files_exercises (exercise_id, allowed_file_id) "
            "SELECT %s,id FROM allowed_files WHERE name=%s AND extension='zip'",
            [(exercise, "Zip"), (make_exercise, "Makefile")],
        )
        case = insert(
            cursor,
            "INSERT INTO exercise_cases(exercise_id,input_type,output_type,maxmemsize,cputime,stacksize,file_size) VALUES (%s,1,1,128,3,16,1024) RETURNING id",
            [exercise],
        )
        cursor.execute(
            "INSERT INTO exercise_case_files(exercise_case_id,path) VALUES (%s,'data.txt')",
            [case],
        )
        cursor.execute(
            "INSERT INTO compilation_files(exercise_id,path) VALUES (%s,'helper.py')",
            [exercise],
        )
        cursor.execute(
            "INSERT INTO exercise_files(exercise_id,path) VALUES (%s,'statement.txt')",
            [exercise],
        )
        ids = []
        files = {
            f"cases/{case}/in": "21\n",
            f"cases/{case}/out": "42\n",
            f"cases/{case}/files/data.txt": "dados",
            f"files/compilationfiles/{exercise}/helper.py": "value = 42\n",
            f"files/exercisefiles/{exercise}/statement.txt": "Enunciado",
        }
        for attempt, score in enumerate(SCORES, 1):
            key = f"{exercise}/attempt-{attempt}.py"
            receipt = insert(
                cursor,
                "INSERT INTO commits(user_email,exercise_id,status,score,aws_key,commit_time) VALUES (%s,%s,5,%s,%s,%s) RETURNING id",
                [OWNER, exercise, score, key, f"{STAMP} 12:0{attempt}:00"],
            )
            cursor.execute(
                """INSERT INTO commits_exercise_cases(commit_id,exercise_case_id,cputime,memused,output,output_type,status)
                VALUES (%s,%s,0.1,1024,'42',1,%s)""",
                [receipt, case, int(attempt == 3)],
            )
            ids.append(receipt)
            files[f"commits/{key}"] = f"print({attempt})\n"
    for key, content in files.items():
        path = SOURCE / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    (SOURCE / "fixture.json").write_text(
        json.dumps([exercise, make_exercise, ids, files])
    )


def verify():
    exercise, make_exercise, ids, files = json.loads(
        (SOURCE / "fixture.json").read_text()
    )
    assert ExerciseZipProfile.objects.get(pk=exercise).language == "auto"
    assert ExerciseZipProfile.objects.get(pk=make_exercise).language == "make"
    with override_settings(RUNCODES_STORAGE_ROOT=TARGET, ALLOWED_HOSTS=["testserver"]):
        call_command("migrate_historical_archive", str(SOURCE))
        assert not TARGET.exists()
        call_command("migrate_historical_archive", str(SOURCE), "--apply")
        call_command("migrate_historical_archive", str(SOURCE), "--verify")
        for key, content in files.items():
            assert (TARGET / key).read_text() == content

        client = Client()
        client.force_login(get_user_model().objects.get(username=OWNER))
        history = client.get(f"/api/v1/exercises/{exercise}/history")
        assert history.status_code == 200, history.content
        assert [row["id"] for row in history.json()] == ids[::-1]
        for attempt, (receipt, score) in enumerate(zip(ids, SCORES, strict=True), 1):
            detail = client.get(f"/api/v1/submissions/{receipt}").json()
            assert detail["score"] == score and detail["status"] == 5
            assert detail["commit_time"] == f"{STAMP}T12:0{attempt}:00-03:00"
            cases = client.get(f"/api/v1/submissions/{receipt}/cases").json()
            assert cases[0]["status"] == int(attempt == 3)
            download = client.get(f"/api/v1/submissions/{receipt}/file")
            assert (
                b"".join(download.streaming_content) == f"print({attempt})\n".encode()
            )
        client.force_login(get_user_model().objects.get(username=OUTSIDE))
        assert client.get(f"/api/v1/submissions/{ids[0]}/file").status_code == 404

    print(
        "Três tentativas restauradas com datas, notas, resultados por caso e arquivos originais."
    )


if os.environ.get("RUNCODES_ARCHIVE_REHEARSAL") == "seed":
    seed()
else:
    verify()
