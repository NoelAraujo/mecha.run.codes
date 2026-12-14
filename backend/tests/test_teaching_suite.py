"""One GoogleTest package per exercise, graded by test group."""

import base64
import io
import json
import os
import zipfile
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase
from django.utils import timezone

from apps.core.models import (
    LegacyCaseResult,
    LegacyCourse,
    LegacyEnrollment,
    LegacyExercise,
    LegacyExerciseCase,
    LegacyExerciseCaseFile,
    LegacyOffering,
    LegacySubmission,
    LegacyUniversity,
    LegacyUser,
)
from apps.core.suite_package import discover_groups, prepare_package

TESTS = """
#include <gtest/gtest.h>
TEST(Basico, Um) {}
TEST(Basico, Dois) {}
typedef Fixture Exato;
TEST_F(Exato, Um) {}
TEST_P(Parametrico, Um) {}
// TEST(Comentado, Um) {}
/*
TEST_F(TambemComentado, Um) {}
*/
const char *s = "/*";
TEST(Depois, DaString) {}
TEST(Desligado, DISABLED_Um) {}
"""


def package(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return SimpleUploadedFile("lab.zip", buffer.getvalue())


def lab(tests=TESTS, **extra):
    return package(
        {
            "lab1/CMakeLists.txt": "project(lab)",
            "lab1/test/testLab.cpp": tests,
            "lab1/data/cidades.tsp": "1 2 3",
            "lab1/lib/Tick.h": "",
            "lab1/lib/libsol.a": b"!<arch>\n",
            "lab1/src/hash.cpp": "// esqueleto",
            "lab1/srcok/hash.cpp": "// gabarito",
            "lab1/compilarLabProf": "cmake .",
            "lab1/CMakeLists.txt~": "",
            "lab1/test/.#testLab.cpp": "",
            **extra,
        }
    )


class PackageTests(SimpleTestCase):
    def test_groups_come_from_test_macros_outside_comments(self):
        self.assertEqual(
            discover_groups([TESTS]),
            {"Basico": 2, "Exato": 1, "Parametrico": 1, "Depois": 1},
        )

    def test_groups_behind_a_disabled_preprocessor_block_are_not_listed(self):
        source = """
#ifdef RUN_DELETION_TESTS
TEST_F(Delecao, Um) {}
#else
TEST(SemDelecao, Um) {}
#endif
#if 0
TEST(Zero, Um) {}
#endif
#ifndef TAMANHO
#define TAMANHO 10
TEST(Padrao, Um) {}
#endif
#ifdef __linux__
TEST(Linux, Um) {}
#endif
"""
        self.assertEqual(
            list(discover_groups([source])), ["SemDelecao", "Padrao", "Linux"]
        )
        # Defined by the project: the block is compiled.
        self.assertIn(
            "Delecao",
            discover_groups([source], "add_compile_definitions(RUN_DELETION_TESTS)"),
        )
        self.assertNotIn(
            "Delecao",
            discover_groups([source], "# add_compile_definitions(RUN_DELETION_TESTS)"),
        )

    def test_lab_folder_is_accepted_and_the_solution_is_not_stored(self):
        prepared = prepare_package(lab())
        with zipfile.ZipFile(io.BytesIO(prepared.content)) as stored:
            self.assertEqual(
                sorted(stored.namelist()),
                [
                    "CMakeLists.txt",
                    "data/cidades.tsp",
                    "lib/Tick.h",
                    "lib/libsol.a",
                    "test/testLab.cpp",
                ],
            )
        self.assertIn("srcok/hash.cpp", prepared.ignored)
        self.assertEqual(
            list(prepared.groups), ["Basico", "Exato", "Parametrico", "Depois"]
        )

    def test_rejects_packages_it_cannot_grade(self):
        for upload in (
            package({"test/a.cpp": "TEST(A, B) {}"}),
            lab(tests="int main() {}"),
            package({"CMakeLists.txt": "", "../fora.cpp": "TEST(A, B) {}"}),
            lab(tests="".join(f"TEST(G{n}, T) {{}}\n" for n in range(26))),
            SimpleUploadedFile("lab.zip", b"nao e zip"),
        ):
            with self.subTest(upload=upload), self.assertRaises(ValueError):
                prepare_package(upload)


@pytest.mark.skipif(
    not os.environ.get("RUNCODES_DB_HOST"),
    reason="Requer PostgreSQL legado; aponte RUNCODES_DB_* e use --reuse-db.",
)
class TestSuiteApiTests(TestCase):
    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.storage = Path(storage.name)
        self.enterContext(self.settings(RUNCODES_STORAGE_ROOT=storage.name))
        university = LegacyUniversity.objects.create(
            abbreviation="ITA", name="ITA", state="SP"
        )
        course = LegacyCourse.objects.create(
            code="CES12", title="Algoritmos", university_id=university.id
        )
        offering = LegacyOffering.objects.create(
            course=course,
            year=2026,
            term=2,
            classroom="T1",
            end_date=date.today() + timedelta(days=30),
            visible_to_enroll=True,
            enrollment_code="CES1212",
        )
        self.teacher = self.client_for("teacher@example.invalid", offering, 2)
        self.student = self.client_for("student@example.invalid", offering, 0)
        self.exercise = LegacyExercise.objects.create(
            offering=offering,
            title="Hash",
            description="",
            user_email="teacher@example.invalid",
            type=0,
            deadline=timezone.now() + timedelta(days=7),
            removed=False,
            ghost=False,
        )
        self.url = f"/api/v1/exercises/{self.exercise.pk}/teaching/test-suite"

    def client_for(self, email, offering, role):
        legacy = LegacyUser.objects.create(
            email=email,
            name=email,
            password="legacy",
            type=role,
            creation=timezone.now(),
            confirmed=True,
        )
        LegacyEnrollment.objects.create(
            offering=offering, user_email=legacy, role=role, banned=False
        )
        client = Client()
        client.force_login(
            get_user_model().objects.create_user(username=email, email=email)
        )
        return client

    def upload(self, upload=None):
        from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart

        body = encode_multipart(BOUNDARY, {"file": upload or lab()})
        return self.teacher.put(self.url, body, content_type=MULTIPART_CONTENT)

    def weigh(self, **weights):
        return self.teacher.patch(
            self.url,
            {"groups": [{"name": k, "weight": v} for k, v in weights.items()]},
            content_type="application/json",
        )

    def stored_group(self, case_id):
        path = self.storage / f"cases/{case_id}/files/ctest-group.json"
        return json.loads(path.read_text())

    def test_one_upload_creates_one_weighted_case_per_group(self):
        response = self.upload()
        self.assertEqual(response.status_code, 200, response.content)
        groups = response.json()["groups"]
        self.assertEqual(
            [(g["name"], g["weight"], g["tests"]) for g in groups],
            [
                ("Basico", 1, 2),
                ("Exato", 1, 1),
                ("Parametrico", 1, 1),
                ("Depois", 1, 1),
            ],
        )
        self.assertIn("srcok/hash.cpp", response.json()["ignored"])
        case_id = groups[0]["case_id"]
        self.assertEqual(
            sorted(
                LegacyExerciseCaseFile.objects.filter(
                    exercise_case_id=case_id
                ).values_list("path", flat=True)
            ),
            ["ctest-group.json", "ctest-suite.zip"],
        )
        self.assertEqual(self.stored_group(case_id)["group"], "Basico")
        self.assertEqual((self.storage / f"cases/{case_id}/in").read_bytes(), b"")
        self.assertEqual(LegacyExerciseCase.objects.get(pk=case_id).cputime, 30)

        listed = self.teacher.get(
            f"/api/v1/exercises/{self.exercise.pk}/teaching/cases"
        ).json()
        self.assertEqual(listed[0]["test_group"], "Basico")
        self.assertEqual(listed[0]["weight"], 1)

    def test_weights_are_saved_and_survive_a_new_upload(self):
        first = {g["name"]: g["case_id"] for g in self.upload().json()["groups"]}
        response = self.weigh(Exato=7)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.stored_group(first["Exato"])["weight"], 7)

        again = self.upload(lab(tests="TEST(Exato, A) {}\nTEST(Novo, A) {}")).json()
        self.assertEqual(
            [(g["name"], g["weight"]) for g in again["groups"]],
            [("Exato", 7), ("Novo", 1)],
        )
        self.assertEqual(again["groups"][0]["case_id"], first["Exato"])
        self.assertEqual(
            LegacyExerciseCase.objects.filter(exercise=self.exercise).count(), 2
        )

    def test_invalid_weights_change_nothing(self):
        case_id = self.upload().json()["groups"][0]["case_id"]
        all_zero = {"Basico": 0, "Exato": 0, "Parametrico": 0, "Depois": 0}
        for weights in (
            {"Basico": -1},
            {"Basico": 101},
            {"Basico": 3, "Nada": 1},
            all_zero,
        ):
            with self.subTest(weights=weights):
                self.assertEqual(self.weigh(**weights).status_code, 400)
        self.assertEqual(self.stored_group(case_id)["weight"], 1)

    def test_a_group_can_be_worth_nothing(self):
        case_id = self.upload().json()["groups"][0]["case_id"]
        response = self.weigh(Basico=0)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.stored_group(case_id)["weight"], 0)
        self.assertEqual(self.upload().json()["groups"][0]["weight"], 0)

    def test_student_learns_why_code_was_rejected(self):
        message = "Uso não permitido em exercícios com testes unitários: exit."
        for compiled_error, diagnostic, detail in (
            (message, "forbidden_code", message),
            ("a.cpp:1: error", "compilation_failed", None),
        ):
            submission = LegacySubmission.objects.create(
                user_email_id="student@example.invalid",
                exercise=self.exercise,
                commit_time=timezone.now(),
                status=6,
                compiled=False,
                # The grader stores this column in Base64.
                compiled_error=base64.b64encode(compiled_error.encode()).decode(),
            )
            for url in (
                f"/api/v1/submissions/{submission.pk}",
                f"/api/v1/exercises/{self.exercise.pk}/submission-bundle",
            ):
                data = self.student.get(url)
                self.assertEqual(data.status_code, 200, data.content)
                data = data.json()
                if "bundle" in url:
                    rows = data if isinstance(data, list) else data["submissions"]
                    data = next(r for r in rows if r["id"] == submission.pk)
                self.assertEqual(data["diagnostic"], diagnostic)
                self.assertEqual(data["diagnostic_detail"], detail)

    def test_a_group_with_results_cannot_be_removed(self):
        groups = self.upload().json()["groups"]
        submission = LegacySubmission.objects.create(
            user_email_id="student@example.invalid",
            exercise=self.exercise,
            commit_time=timezone.now(),
            status=5,
        )
        LegacyCaseResult.objects.create(
            commit=submission,
            exercise_case_id=groups[0]["case_id"],
            cputime=0,
            memused=0,
            output="",
            output_type=1,
            status=1,
        )
        response = self.upload(lab(tests="TEST(Outro, A) {}"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("Basico", response.content.decode())
        self.assertEqual(len(self.teacher.get(self.url).json()["groups"]), 4)
        self.assertEqual(self.teacher.delete(self.url).status_code, 400)

    def test_removing_the_package_keeps_manual_cases(self):
        manual = self.teacher.post(
            f"/api/v1/exercises/{self.exercise.pk}/teaching/cases",
            {"cases": [{"input": "1", "output": "1"}]},
            content_type="application/json",
        ).json()["ids"]
        self.upload()
        self.assertEqual(self.teacher.delete(self.url).status_code, 204)
        self.assertEqual(
            list(
                LegacyExerciseCase.objects.filter(exercise=self.exercise).values_list(
                    "pk", flat=True
                )
            ),
            manual,
        )
        self.assertEqual(self.teacher.get(self.url).json()["groups"], [])

    def test_students_cannot_read_or_change_the_package(self):
        self.upload()
        self.assertEqual(self.student.get(self.url).status_code, 403)
        self.assertEqual(self.student.delete(self.url).status_code, 403)

    def test_group_cases_are_managed_only_through_the_package(self):
        case_id = self.upload().json()["groups"][0]["case_id"]
        base = f"/api/v1/exercises/{self.exercise.pk}/teaching/cases/{case_id}"
        self.assertEqual(self.teacher.delete(f"{base}/ctest-suite").status_code, 400)
        record = LegacyExerciseCaseFile.objects.get(
            exercise_case_id=case_id, path="ctest-group.json"
        )
        self.assertEqual(
            self.teacher.delete(f"{base}/files/{record.pk}").status_code, 400
        )
        reserved = SimpleUploadedFile("ctest-group.json", b"{}")
        self.assertEqual(
            self.teacher.post(f"{base}/files", {"file": reserved}).status_code, 400
        )
