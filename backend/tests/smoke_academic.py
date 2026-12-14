"""Named integration cases against the disposable Compose PostgreSQL database."""

import os
import unicodedata
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
from zipfile import ZipFile, ZipInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections, models, transaction
from django.test import Client, override_settings
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.core.models import ExerciseZipProfile, LegacyExercise, LegacySubmission

SOURCE = b"print(42)\n"
ROLES = {
    "owner": 0,
    "peer": 0,
    "monitor": 1,
    "teacher": 2,
    "admin": None,
    "outside": None,
}


def insert(cursor, statement, params=()):
    cursor.execute(statement, params)
    return cursor.fetchone()[0]


def create_offering(cursor, tag):
    university = insert(
        cursor,
        "INSERT INTO universities(abbreviation,name) VALUES (%s,'Smoke') RETURNING id",
        [tag],
    )
    course = insert(
        cursor,
        "INSERT INTO courses(code,title,university_id) VALUES (%s,'Smoke',%s) RETURNING id",
        [tag, university],
    )
    return insert(
        cursor,
        "INSERT INTO offerings(course_id,year,term,end_date) "
        "VALUES (%s,2026,2,current_date+1) RETURNING id",
        [course],
    )


class AcademicContractTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(override_settings(ALLOWED_HOSTS=["testserver"]))
        self.enterContext(transaction.atomic())
        self.addCleanup(transaction.set_rollback, True)
        directory = self.enterContext(
            TemporaryDirectory(dir=Path(settings.RUNCODES_STORAGE_ROOT) / "commits")
        )
        self.enterContext(override_settings(RUNCODES_STORAGE_ROOT=directory))
        tag = uuid4().hex[:10]
        self.users = {}
        with connection.cursor() as cursor:
            self.offering = create_offering(cursor, tag)
            for name, role in ROLES.items():
                email = f"{name}-{tag}@example.invalid"
                self.users[name] = get_user_model().objects.create_user(
                    username=email, email=email
                )
                cursor.execute(
                    "INSERT INTO users(email,name,password,type,confirmed) "
                    "VALUES (%s,%s,'unused',%s,true)",
                    [email, name, 3 if name == "admin" else 0],
                )
                if role is not None:
                    cursor.execute(
                        "INSERT INTO enrollments(offering_id,user_email,role) VALUES (%s,%s,%s)",
                        [self.offering, email, role],
                    )
            self.exercise = insert(
                cursor,
                "INSERT INTO exercises(offering_id,title,user_email,deadline,open_date) "
                "VALUES (%s,'Smoke',%s,now()+interval '1 day',now()-interval '1 day') "
                "RETURNING id",
                [self.offering, self.users["teacher"].email],
            )
            cursor.execute(
                "INSERT INTO allowed_files_exercises (exercise_id, allowed_file_id) "
                "SELECT %s,id FROM allowed_files WHERE extension='py'",
                [self.exercise],
            )
            self.submission = insert(
                cursor,
                "INSERT INTO commits(user_email,exercise_id,status,score,aws_key) "
                "VALUES (%s,%s,5,10,'smoke.py') RETURNING id",
                [self.users["owner"].email, self.exercise],
            )
        self.storage = Path(directory)
        file = self.storage / "commits" / "smoke.py"
        file.parent.mkdir()
        file.write_bytes(SOURCE)

    def client_for(self, role):
        client = Client()
        client.force_login(self.users[role])
        return client

    def test_offering_and_exercise_require_membership(self):
        for role in ROLES:
            with self.subTest(role=role):
                client = self.client_for(role)
                expected = 404 if role == "outside" else 200
                for resource in (
                    f"offerings/{self.offering}",
                    f"exercises/{self.exercise}",
                ):
                    self.assertEqual(
                        client.get(f"/api/v1/{resource}").status_code, expected
                    )

    def test_exercise_detail_advertises_teaching_access_by_role(self):
        path = f"/api/v1/exercises/{self.exercise}"
        for role in ("owner", "monitor", "teacher", "admin"):
            with self.subTest(role=role):
                data = self.client_for(role).get(path).json()
                self.assertEqual(data["can_view_results"], role != "owner")

    def test_preview_uses_student_visibility_and_public_case_fields(self):
        opening = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)
        deadline = opening + timedelta(hours=1)
        LegacyExercise.objects.filter(pk=self.exercise).update(
            open_date=opening, deadline=deadline, show_before_opening=False
        )
        teacher = self.client_for("teacher")
        student = self.client_for("owner")
        path = f"/api/v1/exercises/{self.exercise}/student-view"
        with patch("apps.core.student_preview.Now", return_value=models.Value(opening)):
            hidden = teacher.get(path).json()
            self.assertFalse(hidden["visible"])
            self.assertFalse(hidden["can_submit"])
            self.assertIsNone(hidden["exercise"])
            self.assertEqual(hidden["examples"], [])
            self.assertEqual(student.get(path).status_code, 404)

        created = teacher.post(
            f"/api/v1/exercises/{self.exercise}/teaching/cases",
            {
                "cases": [
                    {
                        "input": "public input",
                        "output": "private output",
                        "show_input": True,
                    },
                    {
                        "input": "private input",
                        "output": "public output",
                        "show_expected_output": True,
                    },
                    {"input": "private input", "output": "private output"},
                ]
            },
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        with patch(
            "apps.core.student_preview.Now",
            return_value=models.Value(opening + timedelta(microseconds=1)),
        ):
            visible = student.get(path).json()
            self.assertEqual(visible, teacher.get(path).json())
            self.assertTrue(visible["can_submit"])
            self.assertEqual(
                visible["examples"],
                [
                    {"input": "public input"},
                    {"expected_output": "public output"},
                ],
            )
            self.assertEqual(
                visible["formats"], [{"extension": "py", "max_bytes": 1_000_000}]
            )
            self.assertEqual(visible["deadline"], "2026-11-24T17:00:00-03:00")
            self.assertEqual(self.client_for("outside").get(path).status_code, 404)
        with patch(
            "apps.core.student_preview.Now", return_value=models.Value(deadline)
        ):
            closed = teacher.get(path).json()
            self.assertTrue(closed["visible"])
            self.assertFalse(closed["can_submit"])

    def test_student_reads_published_auxiliary_files_but_not_case_attachments(
        self,
    ):
        teacher = self.client_for("teacher")
        owner = self.client_for("owner")
        monitor = self.client_for("monitor")
        outside = self.client_for("outside")
        root = f"/api/v1/exercises/{self.exercise}"
        upload = teacher.post(
            f"{root}/teaching/auxiliary",
            {"file": SimpleUploadedFile("material.py", b"# material")},
        )
        self.assertEqual(upload.status_code, 201, upload.content)
        auxiliary_id = upload.json()["id"]
        published = [{"id": auxiliary_id, "path": "material.py"}]

        for role in ("owner", "monitor", "teacher"):
            with self.subTest(role=role):
                view = self.client_for(role).get(f"{root}/student-view")
                self.assertEqual(view.status_code, 200, view.content)
                self.assertEqual(view.json()["auxiliary"], published)

        download = f"{root}/auxiliary/{auxiliary_id}"
        response = owner.get(download)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(b"".join(response.streaming_content), b"# material")
        self.assertEqual(monitor.get(download).status_code, 200)
        self.assertEqual(outside.get(download).status_code, 404)

        # Upload e exclusão continuam restritos ao professor/administrador.
        forbidden = SimpleUploadedFile("forbidden.py", b"x")
        self.assertEqual(
            owner.post(f"{root}/teaching/auxiliary", {"file": forbidden}).status_code,
            403,
        )
        self.assertEqual(
            monitor.delete(f"{root}/teaching/auxiliary/{auxiliary_id}").status_code,
            403,
        )

        # Arquivos de caso continuam fora da visão do aluno, aberto ou fechado.
        created = teacher.post(
            f"{root}/teaching/cases",
            {"cases": [{"input": "1\n", "output": "1\n"}]},
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        case_file = teacher.post(
            f"{root}/teaching/cases/{created.json()['ids'][0]}/files",
            {"file": SimpleUploadedFile("closed-case.dat", b"secret")},
        )
        self.assertEqual(case_file.status_code, 201, case_file.content)
        self.assertEqual(
            owner.get(f"{root}/student-view").json()["auxiliary"], published
        )

        with patch(
            "apps.core.student_preview.Now",
            return_value=models.Value(datetime(2020, 1, 1, tzinfo=UTC)),
        ):
            self.assertEqual(owner.get(f"{root}/student-view").status_code, 404)
            self.assertEqual(owner.get(download).status_code, 404)
            hidden = teacher.get(f"{root}/student-view").json()
            self.assertFalse(hidden["visible"])
            self.assertEqual(hidden["auxiliary"], [])
            # A equipe continua podendo conferir a prévia e o material antes da abertura.
            self.assertEqual(monitor.get(download).status_code, 200)
            self.assertEqual(teacher.get(download).status_code, 200)

    def test_teacher_can_preflight_reference_without_submitting(self):
        teacher = self.client_for("teacher")
        path = f"/api/v1/exercises/{self.exercise}/teaching/reference-preflight"
        original = LegacySubmission.objects.filter(exercise_id=self.exercise).count()
        saved = set(self.storage.rglob("*"))
        file = {"file": SimpleUploadedFile("reference.py", b"print(1)")}
        blocked = self.client_for("owner").post(path, file)
        self.assertEqual(blocked.status_code, 403, blocked.content)
        file["file"].seek(0)
        report = teacher.post(path, file)
        self.assertEqual(report.status_code, 200, report.content)
        self.assertEqual(
            report.json(),
            {"total_cases": 0, "checked_cases": 0, "issues": [], "project": None},
        )
        self.assertEqual(
            LegacySubmission.objects.filter(exercise_id=self.exercise).count(), original
        )
        self.assertEqual(
            self.configure_zip(language="py", entry_point="main.py").status_code, 200
        )
        payload = self.zip_bytes(
            {"project/main.py": "print(42)", "project/lib/example.py": ""}
        )
        report = teacher.post(
            path, {"file": SimpleUploadedFile("reference.zip", payload)}
        )
        self.assertEqual(report.status_code, 200, report.content)
        self.assertEqual(report.json()["project"]["sources"], ["main.py"])
        self.assertEqual(
            LegacySubmission.objects.filter(exercise_id=self.exercise).count(), original
        )
        self.assertEqual(set(self.storage.rglob("*")), saved)

    def test_submission_and_download_require_ownership_or_staff_role(self):
        for role in ROLES:
            with self.subTest(role=role):
                client = self.client_for(role)
                permitted = role not in {"peer", "outside"}
                path = f"/api/v1/submissions/{self.submission}"
                response = client.get(path)
                self.assertEqual(response.status_code, 200 if permitted else 404)
                if permitted:
                    self.assertEqual(response.json()["score"], "10.00")
                response = client.get(f"{path}/file")
                self.assertEqual(response.status_code, 200 if permitted else 404)
                if permitted:
                    self.assertEqual(b"".join(response.streaming_content), SOURCE)

    def test_opening_boundary_is_strict_and_deadline_keeps_exercise_readable(self):
        opening = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)
        deadline = opening + timedelta(hours=1)
        LegacyExercise.objects.filter(pk=self.exercise).update(
            open_date=opening, deadline=deadline, show_before_opening=False
        )
        client = self.client_for("owner")
        for instant, expected in (
            (opening - timedelta(microseconds=1), 404),
            (opening, 404),
            (opening + timedelta(microseconds=1), 200),
            (deadline, 200),
            (deadline + timedelta(microseconds=1), 200),
        ):
            with (
                self.subTest(instant=instant),
                patch("apps.core.academic.Now", return_value=models.Value(instant)),
            ):
                self.assertEqual(
                    client.get(f"/api/v1/exercises/{self.exercise}").status_code,
                    expected,
                )

    def test_legacy_wall_clock_uses_sao_paulo_offset(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE exercises SET open_date=TIMESTAMP '2026-11-24 16:00:00' WHERE id=%s",
                [self.exercise],
            )
        client = self.client_for("owner")
        instant = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)
        with patch("apps.core.academic.Now", return_value=models.Value(instant)):
            self.assertEqual(
                client.get(f"/api/v1/exercises/{self.exercise}").status_code, 404
            )
        visible_at = instant + timedelta(microseconds=1)
        with patch("apps.core.academic.Now", return_value=models.Value(visible_at)):
            response = client.get(f"/api/v1/exercises/{self.exercise}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["open_date"], "2026-11-24T16:00:00-03:00")

    def test_google_callback_checks_domain_before_linking(self):
        with (
            override_settings(GOOGLE_HOSTED_DOMAIN="example.invalid"),
            patch("apps.core.identity.google_client") as provider,
        ):
            client = Client()
            claims = {
                "email": self.users["peer"].email,
                "email_verified": True,
                "hd": "wrong.invalid",
            }
            provider.return_value.authorize_access_token.return_value = {
                "userinfo": claims
            }
            self.assertEqual(
                client.get("/api/v1/session/google/callback").status_code, 400
            )
            claims["hd"] = "example.invalid"
            self.assertEqual(
                client.get("/api/v1/session/google/callback").status_code, 302
            )
            self.assertEqual(
                client.session["_auth_user_id"], str(self.users["peer"].pk)
            )

    def submit(self, client, attempt, name="solution.py", content=SOURCE):
        return client.post(
            f"/api/v1/exercises/{self.exercise}/submissions",
            {"attempt": str(attempt), "file": SimpleUploadedFile(name, content)},
        )

    def test_submission_replays_after_close_and_rejects_changed_content(self):
        client = self.client_for("owner")
        attempt = uuid4()
        response = self.submit(client, attempt)
        self.assertEqual(response.status_code, 201, response.content)
        receipt = response.json()
        stored = LegacySubmission.objects.get(pk=receipt["id"])
        self.assertEqual(stored.status, 0)
        self.assertEqual(
            (self.storage / "commits" / stored.aws_key).read_bytes(), SOURCE
        )

        LegacyExercise.objects.filter(pk=self.exercise).update(
            deadline=datetime(2026, 11, 24, 19, tzinfo=UTC)
        )
        at_deadline = datetime(2026, 11, 24, 19, tzinfo=UTC)
        with patch("apps.core.submissions.Now", return_value=models.Value(at_deadline)):
            replay = self.submit(client, attempt)
            self.assertEqual(replay.status_code, 200)
            self.assertEqual(replay.json(), receipt)
            self.assertEqual(
                self.submit(client, attempt, content=b"print(0)").status_code, 409
            )
            self.assertEqual(self.submit(client, uuid4()).status_code, 400)
        self.assertEqual(
            LegacySubmission.objects.filter(exercise_id=self.exercise).count(), 2
        )

    def zip_bytes(self, files):
        buffer = BytesIO()
        with ZipFile(buffer, "w") as bundle:
            for name, text in files.items():
                bundle.writestr(ZipInfo(name), text)
        return buffer.getvalue()

    def configure_zip(self, role="teacher", **profile):
        return self.client_for(role).put(
            f"/api/v1/teaching/exercises/{self.exercise}/zip-profile",
            {"language": "c", **profile},
            content_type="application/json",
        )

    def test_zip_needs_a_profile_that_only_teachers_can_set(self):
        project = self.zip_bytes({"main.c": "int main(void){}"})
        owner = self.client_for("owner")
        blocked = self.submit(owner, uuid4(), name="p.zip", content=project)
        self.assertEqual(blocked.status_code, 400, blocked.content)
        self.assertIn("ZIP", str(blocked.json()))
        self.assertEqual(self.configure_zip("owner").status_code, 403)
        response = self.configure_zip()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["language"], "c")
        path = f"/api/v1/teaching/exercises/{self.exercise}/zip-profile"
        self.assertEqual(self.client_for("monitor").get(path).status_code, 200)
        self.assertEqual(self.client_for("owner").get(path).status_code, 200)
        self.assertEqual(self.client_for("outside").get(path).status_code, 404)
        self.assertEqual(self.configure_zip(language="cobol").status_code, 400)
        response = self.client_for("teacher").delete(path)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client_for("teacher").get(path).status_code, 404)

    def test_zip_project_is_stored_byte_identical_and_queued(self):
        self.configure_zip()
        project = self.zip_bytes(
            {"proj/main.c": "int main(void){}", "proj/lib/util.c": ""}
        )
        owner = self.client_for("owner")
        response = self.submit(owner, uuid4(), name="Projeto.ZIP", content=project)
        self.assertEqual(response.status_code, 201, response.content)
        stored = LegacySubmission.objects.get(pk=response.json()["id"])
        self.assertEqual((stored.status, stored.aws_key[-4:]), (0, ".zip"))
        self.assertEqual(
            (self.storage / "commits" / stored.aws_key).read_bytes(), project
        )

    def test_zip_download_and_teacher_exports_preserve_original_archive(self):
        from io import BytesIO
        from zipfile import ZipFile

        self.configure_zip()
        owner = self.client_for("owner")
        project = self.zip_bytes(
            {"src/main.c": "int main(void){return 0;}", "docs/readme.txt": "Exemplo"}
        )
        accepted = self.submit(owner, uuid4(), name="Meu-Projeto.ZIP", content=project)
        self.assertEqual(accepted.status_code, 201, accepted.content)
        receipt = accepted.json()["id"]
        download = owner.get(f"/api/v1/submissions/{receipt}/file")
        self.assertEqual(download["Content-Type"], "application/zip")
        self.assertIn("Meu-Projeto.ZIP", download["Content-Disposition"])
        self.assertEqual(b"".join(download.streaming_content), project)

        teacher = self.client_for("teacher")
        path = f"/api/v1/exercises/{self.exercise}/teaching"
        csv = teacher.get(f"{path}/results.csv")
        self.assertIn("text/csv", csv["Content-Type"])
        self.assertIn(f"exercise-{self.exercise}.csv", csv["Content-Disposition"])
        self.assertIn(f"{receipt},".encode(), b"".join(csv.streaming_content))
        export = teacher.get(f"{path}/submissions.zip")
        self.assertEqual(export["Content-Type"], "application/zip")
        self.assertIn(f"exercise-{self.exercise}.zip", export["Content-Disposition"])
        with ZipFile(BytesIO(b"".join(export.streaming_content))) as archive:
            self.assertEqual(archive.read(f"{receipt}/Meu-Projeto.ZIP"), project)
            self.assertNotIn(f"{receipt}/src/main.c", archive.namelist())

    def test_unsafe_zip_is_refused_with_a_message_and_stores_nothing(self):
        self.configure_zip()
        owner = self.client_for("owner")
        before = LegacySubmission.objects.count()
        for files, expected in (
            ({"../evil.c": "x"}, "caminho"),
            ({"notes.txt": "x"}, "código"),
            ({"my file.c": "x"}, "my file.c"),
        ):
            with self.subTest(files=files):
                response = self.submit(
                    owner, uuid4(), name="p.zip", content=self.zip_bytes(files)
                )
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(expected, str(response.json()["file"]).lower())
        response = self.submit(owner, uuid4(), name="p.zip", content=b"nope")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(LegacySubmission.objects.count(), before)

    def test_inspection_previews_tree_without_creating_a_submission(self):
        self.configure_zip()
        owner = self.client_for("owner")
        before = LegacySubmission.objects.count()
        project = self.zip_bytes({"proj/main.c": "x", "proj/lib/util.c": "yy"})
        path = f"/api/v1/exercises/{self.exercise}/submissions/inspect"
        response = owner.post(path, {"file": SimpleUploadedFile("p.zip", project)})
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["root"], "proj/")
        self.assertEqual(body["sources"], ["lib/util.c", "main.c"])
        self.assertEqual(
            body["files"],
            [{"path": "lib/util.c", "size": 2}, {"path": "main.c", "size": 1}],
        )
        bad = owner.post(
            path, {"file": SimpleUploadedFile("p.zip", self.zip_bytes({"a.txt": ""}))}
        )
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(LegacySubmission.objects.count(), before)

    def test_interrupted_zip_upload_can_be_retried_with_the_same_attempt(self):
        self.configure_zip()
        project = self.zip_bytes({"main.c": "int main(void){}" * 50})
        owner = self.client_for("owner")
        attempt = uuid4()
        before = LegacySubmission.objects.count()
        cut = self.submit(
            owner, attempt, name="p.zip", content=project[: len(project) * 6 // 10]
        )
        self.assertEqual(cut.status_code, 400, cut.content)
        self.assertEqual(LegacySubmission.objects.count(), before)
        self.assertEqual(list((self.storage / "commits" / "web").glob("*")), [])
        done = self.submit(owner, attempt, name="p.zip", content=project)
        self.assertEqual(done.status_code, 201, done.content)
        replay = self.submit(owner, attempt, name="p.zip", content=project)
        self.assertEqual((replay.status_code, replay.json()), (200, done.json()))
        self.assertEqual(LegacySubmission.objects.count(), before + 1)

    def test_zip_snapshot_keeps_selected_profile_after_teacher_changes_it(self):
        teacher = self.configure_zip(language="auto")
        self.assertEqual(teacher.status_code, 200, teacher.content)
        owner = self.client_for("owner")
        attempt = uuid4()
        archive = self.zip_bytes({"main.py": "", "lib/aux.py": "", "helper.c": ""})
        response = self.submit(owner, attempt, name="Meu projeto.zip", content=archive)
        self.assertEqual(response.status_code, 201, response.content)
        pk = response.json()["id"]

        changed = self.configure_zip(language="c")
        self.assertEqual(changed.status_code, 200, changed.content)
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT language, entry_point, original_filename, image_reference
                FROM zip_submission_profiles WHERE submission_id = %s""",
                [pk],
            )
            self.assertEqual(
                cursor.fetchone(), ("py", "main.py", "Meu projeto.zip", None)
            )

        teacher_client = self.client_for("teacher")
        deleted = teacher_client.delete(
            f"/api/v1/teaching/exercises/{self.exercise}/zip-profile"
        )
        self.assertEqual(deleted.status_code, 204)
        replay = self.submit(owner, attempt, name="Outro nome.zip", content=archive)
        self.assertEqual(replay.status_code, 200, replay.content)
        self.assertEqual(replay.json()["id"], pk)

    def test_requeueing_a_zip_submission_keeps_the_original_archive(self):
        self.configure_zip()
        project = self.zip_bytes({"proj/main.c": "int main(void){}"})
        receipt = self.submit(
            self.client_for("owner"), uuid4(), name="p.zip", content=project
        ).json()
        LegacySubmission.objects.filter(pk=receipt["id"]).update(status=5, score=10)
        response = self.client_for("teacher").post(
            f"/api/v1/submissions/{receipt['id']}/teaching/requeue"
        )
        self.assertEqual(response.status_code, 202, response.content)
        stored = LegacySubmission.objects.get(pk=receipt["id"])
        self.assertEqual(stored.status, 0)
        self.assertEqual(
            (self.storage / "commits" / stored.aws_key).read_bytes(), project
        )

    def test_macos_style_archive_is_listed_with_composed_names(self):
        self.configure_zip(language="py")
        name = unicodedata.normalize("NFD", "ação/main.py")
        project = self.zip_bytes({name: "print(1)", "__MACOSX/ação/._main.py": "x"})
        response = self.client_for("owner").post(
            f"/api/v1/exercises/{self.exercise}/submissions/inspect",
            {"file": SimpleUploadedFile("p.zip", project)},
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["sources"], ["main.py"])
        self.assertEqual(response.json()["root"], "ação/")

    def test_single_file_submissions_still_work_when_zip_is_enabled(self):
        self.configure_zip(language="py")
        response = self.submit(self.client_for("owner"), uuid4())
        self.assertEqual(response.status_code, 201, response.content)

    def test_copying_an_exercise_keeps_the_zip_profile(self):
        self.configure_zip(language="py", entry_point="app/start.py")
        response = self.client_for("teacher").post(
            f"/api/v1/offerings/{self.offering}/teaching/sources",
            {
                "source_id": self.exercise,
                "open_date": "2025-02-01T12:00:00Z",
                "deadline": "2099-02-01T12:00:00Z",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        copy = ExerciseZipProfile.objects.get(pk=response.json()["id"])
        self.assertEqual((copy.language, copy.entry_point), ("py", "app/start.py"))

    def test_submission_validates_file_extension_and_size(self):
        client = self.client_for("owner")
        self.assertEqual(
            self.submit(client, uuid4(), name="wrong.txt").status_code, 400
        )
        self.assertEqual(
            self.submit(client, uuid4(), content=b"a" * 1_000_001).status_code, 400
        )
        self.assertEqual(
            LegacySubmission.objects.filter(exercise_id=self.exercise).count(), 1
        )

    def test_reconciliation_removes_an_orphan_but_keeps_registered_file(self):
        client = self.client_for("owner")
        response = self.submit(client, uuid4())
        registered = LegacySubmission.objects.get(pk=response.json()["id"])
        saved = self.storage / "commits" / registered.aws_key
        orphan = saved.parent / ("a" * 32 + "-" + "b" * 64 + ".py")
        orphan.write_bytes(SOURCE)
        for file in (orphan, saved):
            os.utime(file, (1, 1))
        call_command("reconcile_uploads")
        self.assertFalse(orphan.exists())
        self.assertTrue(saved.exists())

    def test_exhausted_attempt_is_visible_and_requeue_is_guarded(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM commits WHERE status=9 AND grading_exhausted_at IS NOT NULL"
            )
            initial = cursor.fetchone()[0]
            cursor.execute(
                "UPDATE commits SET status=9, grading_exhausted_at=clock_timestamp() WHERE id=%s",
                [self.submission],
            )
        output = StringIO()
        call_command("grading_queue", stdout=output)
        self.assertIn(f"{self.submission}\t", output.getvalue())
        client = Client()
        with override_settings(RUNCODES_GRADING_METRICS=True):
            self.assert_contains_metric(client, initial + 1)
            call_command("grading_queue", requeue=self.submission, stdout=output)
            self.assert_contains_metric(client, initial)
        self.assertEqual(LegacySubmission.objects.get(pk=self.submission).status, 0)
        with self.assertRaises(CommandError):
            call_command("grading_queue", requeue=self.submission, stdout=output)

    def assert_contains_metric(self, client, value):
        response = client.get("/internal/metrics")
        self.assertIn(
            f"runcodes_grading_exhausted_submissions {value}.0".encode(),
            response.content,
        )

    def test_editor_configuration_respects_class_roles(self):
        path = f"/api/v1/exercises/{self.exercise}/teaching/config"
        for role, status in (
            ("owner", 403),
            ("monitor", 403),
            ("outside", 404),
            ("teacher", 200),
            ("admin", 200),
        ):
            with self.subTest(role=role):
                response = self.client_for(role).get(path)
                self.assertEqual(response.status_code, status, response.content)
                if status == 200:
                    self.assertTrue(response.json()["allowed_files"])
        teacher = self.client_for("teacher")
        self.assertEqual(
            teacher.get(f"/api/v1/teaching/offerings/{self.offering}").json()[
                "can_edit"
            ],
            True,
        )
        self.assertEqual(
            self.client_for("monitor")
            .get(f"/api/v1/teaching/offerings/{self.offering}")
            .json()["can_edit"],
            False,
        )
        self.assertEqual(
            self.client_for("outside")
            .get(f"/api/v1/teaching/offerings/{self.offering}")
            .status_code,
            404,
        )
        self.assertFalse(
            self.client_for("owner").get("/api/v1/teaching/profile").json()["is_admin"]
        )
        self.assertTrue(
            self.client_for("admin")
            .get("/api/v1/teaching/profile")
            .json()["can_create_offerings"]
        )
        self.assertEqual(teacher.get("/api/v1/teaching/catalog").status_code, 200)
        self.assertEqual(
            self.client_for("owner").get("/api/v1/teaching/catalog").status_code, 403
        )

    def test_teacher_archives_and_restores_without_losing_deliveries(self):
        path = f"/api/v1/exercises/{self.exercise}/teaching/archive"
        teacher = self.client_for("teacher")
        monitor = self.client_for("monitor")
        owner = self.client_for("owner")
        body = {"archived": True}
        self.assertEqual(
            monitor.post(path, body, content_type="application/json").status_code, 403
        )
        archived = teacher.post(path, body, content_type="application/json")
        self.assertEqual(archived.status_code, 200, archived.content)
        self.assertEqual(
            owner.get(f"/api/v1/exercises/{self.exercise}").status_code, 404
        )
        listing = teacher.get(f"/api/v1/offerings/{self.offering}/teaching/archived")
        self.assertIn(self.exercise, [item["id"] for item in listing.json()])
        restored = teacher.post(
            path, {"archived": False}, content_type="application/json"
        )
        self.assertEqual(restored.status_code, 200, restored.content)
        self.assertEqual(
            owner.get(f"/api/v1/exercises/{self.exercise}").status_code, 200
        )
        self.assertTrue(LegacySubmission.objects.filter(pk=self.submission).exists())

    def test_admin_can_search_and_edit_accounts_without_exposing_passwords(self):
        email = self.users["owner"].email
        path = "/api/v1/administration/accounts"
        self.assertEqual(self.client_for("teacher").get(path).status_code, 403)
        admin = self.client_for("admin")
        response = admin.get(path, {"search": email})
        self.assertEqual(response.status_code, 200, response.content)
        result = response.json()[0]
        self.assertEqual(result["email"], email)
        self.assertNotIn("password", result)
        response = admin.patch(
            f"{path}/{email}",
            {"type": 2, "name": "Docente"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(
            self.client_for("owner")
            .get("/api/v1/teaching/profile")
            .json()["can_create_offerings"]
        )
        response = admin.patch(
            f"{path}/{self.users['admin'].email}",
            {"confirmed": False},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_administrator_creates_institution_course_and_offering(self):
        client = self.client_for("admin")
        tag = uuid4().hex[:10]
        university = client.post(
            "/api/v1/administration/universities",
            {
                "abbreviation": tag,
                "name": "Homologação",
            },
            content_type="application/json",
        )
        self.assertEqual(university.status_code, 201, university.content)
        course = client.post(
            "/api/v1/administration/courses",
            {
                "code": tag,
                "title": "Programação",
                "university_id": university.json()["id"],
            },
            content_type="application/json",
        )
        self.assertEqual(course.status_code, 201, course.content)
        offering = client.post(
            "/api/v1/teaching/offerings",
            {
                "course": course.json()["id"],
                "year": 2026,
                "term": 2,
                "classroom": "Nova turma",
                "end_date": "2027-01-15",
            },
            content_type="application/json",
        )
        self.assertEqual(offering.status_code, 201, offering.content)
        roster = client.get(f"/api/v1/offerings/{offering.json()['id']}/enrollments")
        self.assertEqual(roster.json()[0]["role"], 2)

    def test_teacher_can_enroll_but_monitor_cannot_promote(self):
        path = f"/api/v1/offerings/{self.offering}/enrollments"
        details = {"email": self.users["outside"].email, "role": 1}
        monitor = self.client_for("monitor")
        self.assertEqual(monitor.get(path).status_code, 200)
        self.assertEqual(monitor.post(path, details).status_code, 403)
        teacher = self.client_for("teacher")
        self.assertEqual(teacher.post(path, {**details, "role": 2}).status_code, 403)
        self.assertEqual(teacher.post(path, details).status_code, 200)
        admin = self.client_for("admin")
        response = admin.post(path, {"email": self.users["teacher"].email, "role": 0})
        self.assertEqual(response.status_code, 400)

    def enrollment_code(self, cursor, offering, code, *, visible=True, max_students=0):
        cursor.execute(
            "UPDATE offerings SET enrollment_code=%s, visible_to_enroll=%s, "
            "max_students=%s WHERE id=%s",
            [code, visible, max_students, offering],
        )

    def test_student_enrolls_by_code_idempotently(self):
        code = f"T{uuid4().hex[:6].upper()}"
        with connection.cursor() as cursor:
            self.enrollment_code(cursor, self.offering, code)
        path = "/api/v1/enrollments"
        student = self.client_for("outside")
        invalid = student.post(
            path, {"code": "ERRADO123"}, content_type="application/json"
        )
        self.assertEqual(invalid.status_code, 400, invalid.content)
        self.assertIn("Código", invalid.json()["detail"])
        first = student.post(
            path, {"code": f" {code.lower()} "}, content_type="application/json"
        )
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(first.json()["id"], self.offering)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT role,banned FROM enrollments "
                "WHERE offering_id=%s AND user_email=%s",
                [self.offering, self.users["outside"].email],
            )
            self.assertEqual(cursor.fetchone(), (0, False))
        self.assertIn(
            self.offering,
            [item["id"] for item in student.get("/api/v1/offerings").json()],
        )
        again = student.post(path, {"code": code}, content_type="application/json")
        self.assertEqual(again.status_code, 200, again.content)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM enrollments "
                "WHERE offering_id=%s AND user_email=%s",
                [self.offering, self.users["outside"].email],
            )
            self.assertEqual(cursor.fetchone()[0], 1)
        with connection.cursor() as cursor:
            self.enrollment_code(cursor, self.offering, code, visible=False)
        closed = student.post(path, {"code": code}, content_type="application/json")
        self.assertEqual(closed.status_code, 400, closed.content)
        with connection.cursor() as cursor:
            self.enrollment_code(cursor, self.offering, code)
            cursor.execute(
                "UPDATE enrollments SET banned=true "
                "WHERE offering_id=%s AND user_email=%s",
                [self.offering, self.users["outside"].email],
            )
        blocked = student.post(path, {"code": code}, content_type="application/json")
        self.assertEqual(blocked.status_code, 403, blocked.content)
        self.assertIn("bloqueado", blocked.json()["detail"])

    def test_enrollment_code_respects_student_limit(self):
        tag = uuid4().hex[:10]
        code = f"T{uuid4().hex[:6].upper()}"
        with connection.cursor() as cursor:
            offering = create_offering(cursor, tag)
            self.enrollment_code(cursor, offering, code, max_students=1)
            cursor.execute(
                "INSERT INTO enrollments(offering_id,user_email,role,banned) "
                "VALUES (%s,%s,0,false)",
                [offering, self.users["owner"].email],
            )
        path = "/api/v1/enrollments"
        student = self.client_for("outside")
        full = student.post(path, {"code": code}, content_type="application/json")
        self.assertEqual(full.status_code, 400, full.content)
        self.assertIn("limite", full.json()["detail"])
        member = self.client_for("owner").post(
            path, {"code": code}, content_type="application/json"
        )
        self.assertEqual(member.status_code, 200, member.content)
        self.assertIn(
            offering,
            [
                item["id"]
                for item in self.client_for("owner").get("/api/v1/offerings").json()
            ],
        )
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM enrollments WHERE offering_id=%s",
                [offering],
            )
            self.assertEqual(cursor.fetchone()[0], 1)

    def test_teacher_reuses_allowed_exercise_with_independent_cases(self):
        teacher = self.client_for("teacher")
        original = f"/api/v1/exercises/{self.exercise}/teaching"
        batch = {"cases": [{"input": "2", "output": "4"}]}
        case = teacher.post(
            f"{original}/cases", batch, content_type="application/json"
        ).json()["ids"][0]
        path = f"/api/v1/offerings/{self.offering}/teaching/sources"
        data = {
            "source_id": self.exercise,
            "open_date": "2025-02-01T12:00:00Z",
            "deadline": "2099-02-01T12:00:00Z",
        }
        self.assertEqual(
            self.client_for("monitor")
            .post(path, data, content_type="application/json")
            .status_code,
            403,
        )
        response = teacher.post(path, data, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        copied = response.json()["id"]
        self.assertNotEqual(copied, self.exercise)
        new_cases = teacher.get(f"/api/v1/exercises/{copied}/teaching/cases").json()
        self.assertEqual(len(new_cases), 1)
        copied_case = new_cases[0]["id"]
        self.assertNotEqual(case, copied_case)
        self.assertEqual(
            (self.storage / "cases" / str(copied_case) / "out").read_text(), "4"
        )
        self.assertTrue(
            LegacySubmission.objects.filter(exercise=self.exercise).exists()
        )
        self.assertFalse(LegacySubmission.objects.filter(exercise_id=copied).exists())

    def test_teacher_publishes_and_edits_exercise(self):
        client = self.client_for("teacher")
        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM allowed_files WHERE extension='py'")
            allowed = cursor.fetchone()[0]
        path = f"/api/v1/offerings/{self.offering}/exercises"
        exercise = {
            "title": "Novo exercício",
            "type": 0,
            "allowed_files": [allowed],
            "open_date": "2020-01-01T00:00:00-03:00",
            "deadline": "2099-01-01T00:00:00-03:00",
        }
        self.assertEqual(
            client.post(
                path,
                {**exercise, "deadline": exercise["open_date"]},
                content_type="application/json",
            ).status_code,
            400,
        )
        response = client.post(path, exercise, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        detail = f"/api/v1/exercises/{response.json()['id']}"
        self.assertEqual(self.client_for("owner").get(detail).status_code, 200)
        result = client.patch(
            detail, {"title": "Exercício editado"}, content_type="application/json"
        )
        self.assertEqual(result.json()["title"], "Exercício editado")

    def test_cases_and_auxiliary_files_use_worker_storage(self):
        client = self.client_for("teacher")
        path = f"/api/v1/exercises/{self.exercise}/teaching"
        batch = {
            "cases": [
                {"input": "21\n", "output": "42\n"},
                {"input": "9\n", "output": "18\n"},
            ]
        }
        reply = client.post(f"{path}/cases", batch, content_type="application/json")
        self.assertEqual(reply.status_code, 201, reply.content)
        for value, case in zip(batch["cases"], reply.json()["ids"], strict=True):
            directory = self.storage / "cases" / str(case)
            self.assertEqual((directory / "in").read_text(), value["input"])
            self.assertEqual((directory / "out").read_text(), value["output"])
        owner = self.client_for("owner")
        self.assertEqual(owner.get(f"{path}/cases").status_code, 403)
        upload = client.post(
            f"{path}/auxiliary", {"file": SimpleUploadedFile("helper.py", b"# helper")}
        )
        self.assertEqual(upload.status_code, 201, upload.content)
        directory = self.storage / "files" / "compilationfiles" / str(self.exercise)
        duplicate = client.post(
            f"{path}/auxiliary", {"file": SimpleUploadedFile("helper.py", b"changed")}
        )
        self.assertEqual(duplicate.status_code, 400, duplicate.content)
        self.assertEqual((directory / "helper.py").read_bytes(), b"# helper")
        excessive_batch = client.post(
            f"{path}/cases",
            {"cases": [batch["cases"][0]] * 26},
            content_type="application/json",
        )
        self.assertEqual(excessive_batch.status_code, 400)
        self.assertEqual(len(client.get(f"{path}/cases").json()), 2)

    def test_teacher_edits_cases_and_manages_case_and_compilation_files(self):
        teacher = self.client_for("teacher")
        monitor = self.client_for("monitor")
        root = f"/api/v1/exercises/{self.exercise}/teaching"
        result = teacher.post(
            f"{root}/cases",
            {"cases": [{"input": "7\n", "output_type": 3, "output_base64": "AP8="}]},
            content_type="application/json",
        )
        self.assertEqual(result.status_code, 201, result.content)
        case_id = result.json()["ids"][0]
        path = f"{root}/cases/{case_id}"
        self.assertEqual(monitor.get(path).status_code, 403)
        self.assertEqual(teacher.get(path).json()["output_base64"], "AP8=")
        self.assertEqual(
            (self.storage / "cases" / str(case_id) / "out").read_bytes(),
            bytes((0, 255)),
        )
        edited = teacher.patch(
            path,
            {
                "output_type": 2,
                "output": "7.0\n",
                "abs_error": 0.01,
                "seconds": 5,
                "show_expected_output": True,
            },
            content_type="application/json",
        )
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertEqual(edited.json()["output"], "7.0\n")
        self.assertEqual(edited.json()["abs_error"], 0.01)
        self.assertEqual(edited.json()["cputime"], 5)

        for files in (f"{path}/files", f"{root}/auxiliary"):
            with self.subTest(files=files):
                upload = teacher.post(
                    files, {"file": SimpleUploadedFile("data.txt", b"7")}
                )
                self.assertEqual(upload.status_code, 201, upload.content)
                location = f"{files}/{upload.json()['id']}"
                response = teacher.get(location)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(b"".join(response.streaming_content), b"7")
                self.assertEqual(teacher.delete(location).status_code, 204)
                self.assertEqual(teacher.get(location).status_code, 404)

        LegacySubmission.objects.filter(pk=self.submission).update(status=0)
        self.assertEqual(teacher.delete(path).status_code, 400)
        LegacySubmission.objects.filter(pk=self.submission).update(status=5)
        with connection.cursor() as cursor:
            history_id = insert(
                cursor,
                "INSERT INTO commits_exercise_cases "
                "(commit_id,exercise_case_id,cputime,memused,output,output_type,status) "
                "VALUES (%s,%s,0,0,'7',1,1) RETURNING id",
                [self.submission, case_id],
            )
            self.assertEqual(teacher.delete(path).status_code, 400)
            self.assertEqual(teacher.get(path).status_code, 200)
            cursor.execute(
                "DELETE FROM commits_exercise_cases WHERE id=%s", [history_id]
            )
        self.assertEqual(teacher.delete(path).status_code, 204)
        self.assertEqual(teacher.get(path).status_code, 404)

    def test_export_and_requeue_are_restricted_to_class_staff(self):
        from io import BytesIO
        from zipfile import ZipFile

        path = f"/api/v1/exercises/{self.exercise}/teaching"
        owner = self.client_for("owner")
        teacher = self.client_for("teacher")
        self.assertEqual(owner.get(f"{path}/results.csv").status_code, 404)
        response = teacher.get(f"{path}/results.csv")
        self.assertIn(b"10.00", b"".join(response.streaming_content))
        response = teacher.get(f"{path}/submissions.zip")
        with ZipFile(BytesIO(b"".join(response.streaming_content))) as archive:
            self.assertEqual(archive.read(f"{self.submission}/smoke.py"), SOURCE)
        source = self.storage / "commits" / "smoke.py"
        with source.open("wb") as stream:
            stream.truncate(25_000_001)
        self.assertEqual(teacher.get(f"{path}/submissions.zip").status_code, 400)
        requeue = f"/api/v1/submissions/{self.submission}/teaching/requeue"
        self.assertEqual(owner.post(requeue).status_code, 404)
        queued = teacher.post(requeue)
        self.assertEqual(queued.status_code, 202, queued.content)
        self.assertEqual(queued.json()["score"], "0.00")
        self.assertEqual(teacher.post(requeue).status_code, 400)

    def test_batch_regrade_uses_latest_attempts_from_the_request(self):
        path = f"/api/v1/exercises/{self.exercise}/teaching/jobs"
        teacher = self.client_for("teacher")
        monitor = self.client_for("monitor")
        self.assertEqual(
            monitor.post(
                path, {"kind": "regrade"}, content_type="application/json"
            ).status_code,
            403,
        )
        with connection.cursor() as cursor:
            latest = insert(
                cursor,
                "INSERT INTO commits(user_email,exercise_id,commit_time,status,score,aws_key) "
                "VALUES (%s,%s,now()+interval '1 second',5,10,'smoke.py') RETURNING id",
                [self.users["owner"].email, self.exercise],
            )
            active = insert(
                cursor,
                "INSERT INTO commits(user_email,exercise_id,status,score,aws_key) "
                "VALUES (%s,%s,1,0,'smoke.py') RETURNING id",
                [self.users["peer"].email, self.exercise],
            )
        job = teacher.post(path, {"kind": "regrade"}, content_type="application/json")
        self.assertEqual(job.status_code, 202, job.content)
        self.assertEqual(job.json()["status"], "queued")
        job_url = job.headers["Location"]
        repeated = teacher.post(
            path, {"kind": "regrade"}, content_type="application/json"
        )
        self.assertEqual(repeated.json()["id"], job.json()["id"])
        with connection.cursor() as cursor:
            subsequent = insert(
                cursor,
                "INSERT INTO commits(user_email,exercise_id,commit_time,status,score,aws_key) "
                "VALUES (%s,%s,now()+interval '2 seconds',5,10,'smoke.py') RETURNING id",
                [self.users["owner"].email, self.exercise],
            )

        call_command("run_teaching_jobs", "--once")
        outcome = teacher.get(job_url).json()
        self.assertEqual(outcome["status"], "succeeded", outcome)
        self.assertEqual(
            (outcome["total"], outcome["processed"], outcome["skipped"]), (2, 1, 1)
        )
        self.assertEqual(LegacySubmission.objects.get(pk=latest).status, 0)
        self.assertEqual(LegacySubmission.objects.get(pk=self.submission).status, 5)
        self.assertEqual(LegacySubmission.objects.get(pk=subsequent).status, 5)
        self.assertEqual(outcome["skipped_submissions"], [active])
        self.assertTrue(outcome["retryable"])
        self.assertEqual(monitor.post(f"{job_url}/retry").status_code, 403)
        LegacySubmission.objects.filter(pk=active).update(status=5)
        retry = teacher.post(f"{job_url}/retry")
        self.assertEqual(retry.status_code, 202, retry.content)
        self.assertEqual(retry.json()["total"], 1)
        call_command("run_teaching_jobs", "--once")
        self.assertEqual(LegacySubmission.objects.get(pk=active).status, 0)
        self.assertEqual(LegacySubmission.objects.get(pk=subsequent).status, 5)
        replay = teacher.post(f"{job_url}/retry")
        self.assertEqual(replay.json()["id"], retry.json()["id"])
        self.assertFalse(teacher.get(job_url).json()["retryable"])

    def test_async_export_downloads_over_the_interactive_limit(self):
        from io import BytesIO
        from zipfile import ZipFile

        base = f"/api/v1/exercises/{self.exercise}/teaching"
        monitor = self.client_for("monitor")
        owner = self.client_for("owner")
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO commits(user_email,exercise_id,status,score,aws_key) "
                "SELECT %s,%s,5,10,'smoke.py' FROM generate_series(1, 100)",
                [self.users["owner"].email, self.exercise],
            )

        self.assertEqual(monitor.get(f"{base}/submissions.zip").status_code, 400)
        job = monitor.post(
            f"{base}/jobs", {"kind": "export"}, content_type="application/json"
        )
        self.assertEqual(job.status_code, 202, job.content)
        job_url = job.headers["Location"]
        self.assertEqual(monitor.get(f"{job_url}/download").status_code, 404)
        self.assertEqual(owner.get(job_url).status_code, 404)

        call_command("run_teaching_jobs", "--once")
        outcome = monitor.get(job_url).json()
        self.assertEqual(outcome["status"], "succeeded", outcome)
        self.assertEqual(outcome["processed"], 101)
        self.assertEqual(outcome["download_url"], f"{job_url}/download")
        self.assertEqual(owner.get(outcome["download_url"]).status_code, 404)
        response = monitor.get(outcome["download_url"])
        self.assertEqual(response.status_code, 200)
        with ZipFile(BytesIO(b"".join(response.streaming_content))) as archive:
            self.assertEqual(len(archive.namelist()), 101)
            self.assertEqual(archive.read(f"{self.submission}/smoke.py"), SOURCE)

    def test_async_export_records_missing_files_and_hides_partial_archive(self):
        path = f"/api/v1/exercises/{self.exercise}/teaching/jobs"
        client = self.client_for("teacher")
        (self.storage / "commits" / "smoke.py").unlink()
        job = client.post(path, {"kind": "export"}, content_type="application/json")
        self.assertEqual(job.status_code, 202, job.content)

        call_command("run_teaching_jobs", "--once")
        outcome = client.get(job.headers["Location"]).json()
        self.assertEqual(outcome["status"], "failed", outcome)
        self.assertIn(str(self.submission), outcome["error"])
        self.assertIsNone(outcome["download_url"])
        self.assertEqual(list((self.storage / "teaching-exports").iterdir()), [])

    def test_manual_grade_is_persisted_for_manual_exercises(self):
        path = f"/api/v1/submissions/{self.submission}/teaching/grade"
        teacher = self.client_for("teacher")
        monitor = self.client_for("monitor")
        payload = {"score": "8.25"}
        self.assertEqual(
            teacher.patch(path, payload, content_type="application/json").status_code,
            400,
        )
        LegacyExercise.objects.filter(pk=self.exercise).update(type=1)
        self.assertEqual(
            monitor.patch(path, payload, content_type="application/json").status_code,
            403,
        )
        response = teacher.patch(path, payload, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            str(LegacySubmission.objects.get(pk=self.submission).score), "8.25"
        )

    def test_banned_student_loses_access_in_existing_session(self):
        client = self.client_for("owner")
        path = f"/api/v1/submissions/{self.submission}"
        self.assertEqual(client.get(path).status_code, 200)
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE enrollments SET banned=true WHERE offering_id=%s AND user_email=%s",
                [self.offering, self.users["owner"].email],
            )
        self.assertEqual(client.get(path).status_code, 404)


class PasswordRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            override_settings(
                ALLOWED_HOSTS=["testserver"],
                EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
            )
        )
        email = f"reset-{uuid4().hex}@example.invalid"
        self.user = get_user_model().objects.create_user(
            username=email, email=email, password=token_urlsafe()
        )
        self.addCleanup(self.user.delete)

    def test_link_from_email_works_once(self):
        client = Client(enforce_csrf_checks=True)
        csrf = client.get("/api/v1/session/csrf").json()["csrf_token"]
        response = client.post(
            "/api/v1/session/recovery",
            {"email": self.user.email},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(response.status_code, 202)
        link = next(
            line
            for line in mail.outbox[-1].body.splitlines()
            if line.startswith("http")
        )
        fields = {
            key: values[0] for key, values in parse_qs(urlsplit(link).query).items()
        }
        password = token_urlsafe()
        form = {**fields, "new_password1": password, "new_password2": password}
        for expected in (200, 400):
            response = client.post("/api/v1/session/reset", form, HTTP_X_CSRFTOKEN=csrf)
            self.assertEqual(response.status_code, expected)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(password))

    def test_concurrent_requests_cannot_both_redeem_same_token(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        start = Barrier(2)

        def reset(password):
            try:
                client = Client(enforce_csrf_checks=True)
                csrf = client.get("/api/v1/session/csrf").json()["csrf_token"]
                start.wait(timeout=10)
                response = client.post(
                    "/api/v1/session/reset",
                    {
                        "uid": uid,
                        "token": token,
                        "new_password1": password,
                        "new_password2": password,
                    },
                    HTTP_X_CSRFTOKEN=csrf,
                )
                return response.status_code, password
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = dict(pool.map(reset, [token_urlsafe(), token_urlsafe()]))
        self.assertEqual(set(results), {200, 400})
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(results[200]))


class AccountInvitationTests(unittest.TestCase):
    path = "/api/v1/administration/accounts"

    def setUp(self):
        self.enterContext(
            override_settings(
                ALLOWED_HOSTS=["testserver"],
                EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
            )
        )
        self.enterContext(transaction.atomic())
        self.addCleanup(transaction.set_rollback, True)
        self.tag = uuid4().hex[:10]
        self.admin = self.make_account("admin", 3)
        self.teacher = self.make_account("teacher", 2)
        self.client = Client()
        self.client.force_login(self.admin)
        mail.outbox.clear()

    def make_account(self, name, role):
        email = f"{name}-{self.tag}@example.invalid"
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO users(email,name,password,type,confirmed) "
                "VALUES (%s,%s,'unused',%s,true)",
                [email, name, role],
            )
        return get_user_model().objects.create_user(
            username=email, email=email, password=token_urlsafe()
        )

    def invite(self, email, **extra):
        return self.client.post(
            self.path,
            {"email": email, "name": "Nova Docente", "type": 2, **extra},
            content_type="application/json",
        )

    def link_fields(self, message):
        link = next(
            line for line in message.body.splitlines() if line.startswith("http")
        )
        return {
            key: values[0] for key, values in parse_qs(urlsplit(link).query).items()
        }

    def activate(self, fields, password):
        form = {**fields, "new_password1": password, "new_password2": password}
        return Client().post("/api/v1/session/reset", form)

    def test_only_administrators_create_accounts(self):
        client = Client()
        client.force_login(self.teacher)
        response = client.post(
            self.path,
            {"email": f"x-{self.tag}@example.invalid", "name": "X", "type": 2},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(mail.outbox, [])

    def test_invited_teacher_is_pending_until_the_link_sets_a_password(self):
        email = f"novo-{self.tag}@example.invalid"
        response = self.invite(email)
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual((body["email"], body["type"]), (email, 2))
        self.assertFalse(body["confirmed"])
        self.assertNotIn("password", body)
        self.assertEqual([m.to for m in mail.outbox], [[email]])
        user = get_user_model().objects.get(username=email)
        self.assertFalse(user.has_usable_password())
        self.assertFalse(Client().login(username=email, password=""))

        password = token_urlsafe()
        self.assertEqual(
            self.activate(self.link_fields(mail.outbox[0]), password).status_code, 200
        )
        self.assertTrue(Client().login(username=email, password=password))
        with connection.cursor() as cursor:
            cursor.execute("SELECT confirmed FROM users WHERE email=%s", [email])
            self.assertTrue(cursor.fetchone()[0])
        teacher = Client()
        teacher.login(username=email, password=password)
        self.assertTrue(
            teacher.get("/api/v1/teaching/profile").json()["can_create_offerings"]
        )

    def test_duplicate_email_is_rejected_ignoring_case(self):
        response = self.invite(self.teacher.email.upper())
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(mail.outbox, [])

    def test_email_failure_leaves_no_account_behind(self):
        email = f"falha-{self.tag}@example.invalid"
        with patch("apps.core.administration.send_mail", side_effect=OSError):
            response = self.invite(email)
        self.assertEqual(response.status_code, 503, response.content)
        self.assertFalse(get_user_model().objects.filter(username=email).exists())
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM users WHERE email=%s", [email])
            self.assertIsNone(cursor.fetchone())

    def test_resend_invalidates_the_previous_link(self):
        email = f"novo-{self.tag}@example.invalid"
        self.invite(email)
        first = self.link_fields(mail.outbox[0])
        response = self.client.post(f"{self.path}/{email}/invite")
        self.assertEqual(response.status_code, 202, response.content)
        second = self.link_fields(mail.outbox[1])
        self.assertEqual(self.activate(first, token_urlsafe()).status_code, 400)
        self.assertEqual(self.activate(second, token_urlsafe()).status_code, 200)
        self.assertEqual(self.activate(second, token_urlsafe()).status_code, 400)

    def test_resend_is_refused_for_active_accounts(self):
        response = self.client.post(f"{self.path}/{self.teacher.email}/invite")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(mail.outbox, [])

    @override_settings(PASSWORD_RESET_TIMEOUT=-1)
    def test_expired_link_does_not_activate(self):
        email = f"novo-{self.tag}@example.invalid"
        self.invite(email)
        response = self.activate(self.link_fields(mail.outbox[0]), token_urlsafe())
        self.assertEqual(response.status_code, 400)
        with connection.cursor() as cursor:
            cursor.execute("SELECT confirmed FROM users WHERE email=%s", [email])
            self.assertFalse(cursor.fetchone()[0])

    def test_suspended_account_cannot_reactivate_itself_by_recovery(self):
        self.client.patch(
            f"{self.path}/{self.teacher.email}",
            {"confirmed": False},
            content_type="application/json",
        )
        mail.outbox.clear()
        recovery = Client().post(
            "/api/v1/session/recovery",
            {"email": self.teacher.email},
            content_type="application/json",
        )
        self.assertEqual(recovery.status_code, 202)
        fields = self.link_fields(mail.outbox[0])
        self.assertEqual(self.activate(fields, token_urlsafe()).status_code, 200)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT confirmed FROM users WHERE email=%s", [self.teacher.email]
            )
            self.assertFalse(cursor.fetchone()[0])


class InitialAdministratorTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(override_settings(ALLOWED_HOSTS=["testserver"]))
        self.enterContext(transaction.atomic())
        self.addCleanup(transaction.set_rollback, True)
        self.email = f"root-{uuid4().hex[:10]}@example.invalid"
        self.password = token_urlsafe()

    def run_command(self, **options):
        with patch.dict(os.environ, {"RUNCODES_ADMIN_PASSWORD": self.password}):
            call_command(
                "create_administrator",
                email=self.email,
                name="Administrador",
                stdout=StringIO(),
                **options,
            )

    def test_first_administrator_can_sign_in_and_use_the_admin_api(self):
        self.run_command()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT type, confirmed FROM users WHERE email=%s", [self.email]
            )
            self.assertEqual(cursor.fetchone(), (3, True))
        client = Client()
        self.assertTrue(client.login(username=self.email, password=self.password))
        response = client.get("/api/v1/administration/accounts")
        self.assertEqual(response.status_code, 200, response.content)

    def test_existing_account_is_never_overwritten(self):
        self.run_command()
        with (
            patch.dict(os.environ, {"RUNCODES_ADMIN_PASSWORD": token_urlsafe()}),
            self.assertRaises(CommandError),
        ):
            call_command("create_administrator", email=self.email, name="Outro")
        self.assertTrue(
            get_user_model()
            .objects.get(username=self.email)
            .check_password(self.password)
        )

    def test_weak_password_is_rejected_without_creating_records(self):
        self.password = "123"
        with self.assertRaises(CommandError):
            self.run_command()
        self.assertFalse(get_user_model().objects.filter(username=self.email).exists())
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM users WHERE email=%s", [self.email])
            self.assertIsNone(cursor.fetchone())

    def test_missing_password_fails_instead_of_prompting_in_scripts(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("RUNCODES_ADMIN_PASSWORD", None)
            with self.assertRaises(CommandError):
                call_command(
                    "create_administrator",
                    email=self.email,
                    name="X",
                    interactive=False,
                )


suite = unittest.TestSuite(
    unittest.defaultTestLoader.loadTestsFromTestCase(case)
    for case in (
        AcademicContractTests,
        PasswordRecoveryTests,
        AccountInvitationTests,
        InitialAdministratorTests,
    )
)
result = unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful() or result.testsRun == 0:
    raise SystemExit(1)
