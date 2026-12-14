"""Listas de exercícios com abertura e prazo comuns.

Os contratos de serialização rodam na suíte rápida. Os casos de API precisam
das tabelas legadas e do PostgreSQL de homologação:

    PGPASSWORD=asdasd33 RUNCODES_DB_HOST=127.0.0.1 RUNCODES_DB_PORT=55432 \\
    RUNCODES_DB_PASSWORD=asdasd33 .venv/bin/pytest \\
    tests/test_exercise_lists.py -q --reuse-db
"""

import json
import os
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.core.exercise_lists import (
    ExerciseListConflict,
    ExerciseListInput,
    ItemsInput,
    check_revision,
)
from apps.core.models import (
    ExerciseList,
    ExerciseListItem,
    LegacyCourse,
    LegacyEnrollment,
    LegacyExercise,
    LegacyOffering,
    LegacyUniversity,
    LegacyUser,
)

DB_REQUIRED = pytest.mark.skipif(
    not os.environ.get("RUNCODES_DB_HOST"),
    reason="Requer PostgreSQL legado; aponte RUNCODES_DB_* e use --reuse-db.",
)


def iso(moment):
    return moment.isoformat()


class ExerciseListContractTests(SimpleTestCase):
    def test_list_tables_are_managed_new_tables(self):
        self.assertTrue(ExerciseList._meta.managed)
        self.assertTrue(ExerciseListItem._meta.managed)
        self.assertEqual(ExerciseList._meta.db_table, "exercise_lists")
        self.assertEqual(ExerciseListItem._meta.db_table, "exercise_list_items")

    def test_input_requires_opening_before_deadline(self):
        data = ExerciseListInput(
            data={
                "title": "Lista 1",
                "open_date": "2026-03-02T10:00:00",
                "deadline": "2026-03-01T10:00:00",
            }
        )
        self.assertFalse(data.is_valid())
        self.assertIn("abertura", str(data.errors))

    def test_input_normalizes_naive_dates_and_trims_title(self):
        opening = timezone.now() + timedelta(days=1)
        deadline = opening + timedelta(days=7)
        data = ExerciseListInput(
            data={
                "title": "  Ponteiros  ",
                "description": "",
                "open_date": opening.replace(tzinfo=None).isoformat(),
                "deadline": deadline.replace(tzinfo=None).isoformat(),
            }
        )
        self.assertTrue(data.is_valid(), data.errors)
        self.assertEqual(data.validated_data["title"], "Ponteiros")
        self.assertEqual(data.validated_data["description"], "")
        self.assertTrue(timezone.is_aware(data.validated_data["open_date"]))
        self.assertTrue(timezone.is_aware(data.validated_data["deadline"]))

    def test_items_reject_duplicates_and_allow_empty(self):
        duplicated = ItemsInput(data={"exercise_ids": [1, 2, 1]})
        self.assertFalse(duplicated.is_valid())
        empty = ItemsInput(data={"exercise_ids": []})
        self.assertTrue(empty.is_valid(), empty.errors)

    def test_stale_revision_raises_conflict(self):
        with self.assertRaises(ExerciseListConflict):
            check_revision(SimpleNamespace(revision=3), 2)
        check_revision(SimpleNamespace(revision=3), 3)
        check_revision(SimpleNamespace(revision=3), None)
        self.assertEqual(ExerciseListConflict.status_code, 409)


@DB_REQUIRED
class ExerciseListApiTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        tag = uuid4().hex[:8].upper()
        self.university = LegacyUniversity.objects.create(
            abbreviation=f"L{tag[:4]}", name="Instituto de Listas", state="SP"
        )
        self.course = LegacyCourse.objects.create(
            code=f"LST{tag[:4]}", title="Listas", university_id=self.university.id
        )
        self.offering = self.offering_for(self.course, "A", tag)
        self.other_course = LegacyCourse.objects.create(
            code=f"OUT{tag[:4]}", title="Outra", university_id=self.university.id
        )
        self.other_offering = self.offering_for(self.other_course, "B", tag)

        self.admin = self.account(f"admin-{tag}", 3)
        self.teacher = self.account(f"teacher-{tag}", 2)
        self.monitor = self.account(f"monitor-{tag}", 1)
        self.student = self.account(f"student-{tag}", 0)
        self.outsider = self.account(f"outsider-{tag}", 2)

        self.enroll(self.offering, self.teacher, 2)
        self.enroll(self.offering, self.monitor, 1)
        self.enroll(self.offering, self.student, 0)
        self.enroll(self.other_offering, self.outsider, 2)

        self.exercise = self.exercise_in(self.offering, "Primeiro")
        self.other_exercise = self.exercise_in(self.offering, "Segundo")
        self.outside = self.exercise_in(self.offering, "Fora da lista")
        self.foreign = self.exercise_in(self.other_offering, "Outra turma")

        self.teacher_client = self.client_for(self.teacher)
        self.admin_client = self.client_for(self.admin)
        self.monitor_client = self.client_for(self.monitor)
        self.student_client = self.client_for(self.student)
        self.outsider_client = self.client_for(self.outsider)
        self.anonymous = Client()

    def offering_for(self, course, classroom, tag):
        return LegacyOffering.objects.create(
            course=course,
            year=2026,
            term=2,
            classroom=classroom,
            end_date=date.today() + timedelta(days=60),
            visible_to_enroll=True,
            enrollment_code=f"{classroom}{tag[:6]}",
            max_students=20,
            max_exercises=20,
        )

    def account(self, name, role):
        email = f"{name}@example.invalid"
        legacy = LegacyUser.objects.create(
            email=email,
            name=name,
            password="legacy-hash",
            type=role,
            creation=timezone.now(),
            confirmed=True,
        )
        get_user_model().objects.create_user(
            username=email, email=email, password="senha-forte-123"
        )
        return legacy

    def enroll(self, offering, account, role):
        return LegacyEnrollment.objects.create(
            offering=offering, user_email=account, role=role, banned=False
        )

    def exercise_in(self, offering, title):
        return LegacyExercise.objects.create(
            offering=offering,
            title=title,
            user_email=self.teacher.email,
            type=0,
            open_date=self.now - timedelta(days=2),
            deadline=self.now + timedelta(days=2),
            removed=False,
            ghost=False,
        )

    def client_for(self, account):
        client = Client()
        client.force_login(get_user_model().objects.get(username=account.email))
        return client

    def post(self, client, path, payload=None):
        return client.post(
            path,
            json.dumps(payload if payload is not None else {}),
            content_type="application/json",
        )

    def patch(self, client, path, payload):
        return client.patch(path, json.dumps(payload), content_type="application/json")

    def put(self, client, path, payload):
        return client.put(path, json.dumps(payload), content_type="application/json")

    def lists_path(self, offering=None):
        return f"/api/v1/offerings/{(offering or self.offering).id}/exercise-lists"

    def list_path(self, list_id):
        return f"/api/v1/exercise-lists/{list_id}"

    def create_list(self, **overrides):
        payload = {
            "title": "Lista de ponteiros",
            "description": "Resolva até o prazo comum.",
            "open_date": iso(self.now + timedelta(days=1)),
            "deadline": iso(self.now + timedelta(days=8)),
            **overrides,
        }
        response = self.post(self.teacher_client, self.lists_path(), payload)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def add_item(self, list_id, exercise_id, expected=None):
        payload = {"exercise_id": exercise_id}
        if expected is not None:
            payload["expected_revision"] = expected
        response = self.post(
            self.teacher_client,
            f"{self.list_path(list_id)}/items",
            payload,
        )
        return response

    def publish(self, list_id, expected=None, client=None):
        payload = {}
        if expected is not None:
            payload["expected_revision"] = expected
        return self.post(
            client or self.teacher_client,
            f"{self.list_path(list_id)}/publish",
            payload,
        )

    def item_ids(self, payload):
        return [item["exercise_id"] for item in payload["items"]]

    def assert_dates_applied(self, list_payload, exercise):
        exercise.refresh_from_db()
        opening = datetime.fromisoformat(list_payload["open_date"])
        deadline = datetime.fromisoformat(list_payload["deadline"])
        default = timezone.get_default_timezone()
        self.assertEqual(exercise.open_date, timezone.make_naive(opening, default))
        self.assertEqual(exercise.deadline, timezone.make_naive(deadline, default))

    # ---------------------------------------------------------------- criação
    def test_teacher_creates_draft_list(self):
        payload = self.create_list()
        self.assertEqual(payload["offering_id"], self.offering.id)
        self.assertEqual(payload["state"], "draft")
        self.assertEqual(payload["revision"], 1)
        self.assertEqual(payload["items"], [])
        self.assertEqual(payload["item_count"], 0)
        self.assertIsNone(payload["published_at"])
        self.assertTrue(
            ExerciseList.objects.filter(
                pk=payload["id"], created_by=self.teacher.email
            ).exists()
        )

    def test_create_validates_dates_and_title(self):
        inverted = self.post(
            self.teacher_client,
            self.lists_path(),
            {
                "title": "Invertida",
                "open_date": iso(self.now + timedelta(days=5)),
                "deadline": iso(self.now + timedelta(days=1)),
            },
        )
        self.assertEqual(inverted.status_code, 400)
        empty = self.post(
            self.teacher_client,
            self.lists_path(),
            {
                "title": "   ",
                "open_date": iso(self.now + timedelta(days=1)),
                "deadline": iso(self.now + timedelta(days=2)),
            },
        )
        self.assertEqual(empty.status_code, 400)
        self.assertFalse(ExerciseList.objects.filter(title="Invertida").exists())

    def test_student_monitor_and_outsider_cannot_manage_lists(self):
        for client in (self.student_client, self.monitor_client):
            with self.subTest(client=client):
                response = self.post(
                    client,
                    self.lists_path(),
                    {
                        "title": "Sem permissão",
                        "open_date": iso(self.now + timedelta(days=1)),
                        "deadline": iso(self.now + timedelta(days=2)),
                    },
                )
                self.assertEqual(response.status_code, 403)
        created = self.create_list()
        for client in (self.student_client, self.monitor_client):
            with self.subTest(client=client):
                self.assertEqual(
                    self.patch(
                        client, self.list_path(created["id"]), {"title": "Nova"}
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    self.publish(created["id"], client=client).status_code, 403
                )
                self.assertEqual(
                    client.delete(self.list_path(created["id"])).status_code, 403
                )
        self.assertEqual(
            self.post(
                self.outsider_client,
                self.lists_path(),
                {
                    "title": "Outra turma",
                    "open_date": iso(self.now + timedelta(days=1)),
                    "deadline": iso(self.now + timedelta(days=2)),
                },
            ).status_code,
            404,
        )
        self.assertEqual(
            self.outsider_client.get(self.list_path(created["id"])).status_code, 404
        )
        self.assertEqual(self.outsider_client.get(self.lists_path()).status_code, 404)

    def test_anonymous_cannot_read_or_write_lists(self):
        created = self.create_list()
        self.assertIn(self.anonymous.get(self.lists_path()).status_code, (401, 403))
        self.assertIn(
            self.anonymous.get(self.list_path(created["id"])).status_code, (401, 403)
        )
        self.assertIn(self.anonymous.post(self.lists_path()).status_code, (401, 403))

    def test_admin_manages_a_list_without_enrollment(self):
        response = self.post(
            self.admin_client,
            self.lists_path(),
            {
                "title": "Lista do admin",
                "open_date": iso(self.now + timedelta(days=1)),
                "deadline": iso(self.now + timedelta(days=2)),
            },
        )
        self.assertEqual(response.status_code, 201, response.content)
        list_id = response.json()["id"]
        self.assertEqual(self.add_item(list_id, self.exercise.id).status_code, 200)
        self.assertEqual(self.publish(list_id).status_code, 200)

    # ---------------------------------------------------------------- itens
    def test_add_reorder_and_remove_items(self):
        created = self.create_list()
        list_id = created["id"]
        first = self.add_item(list_id, self.exercise.id)
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(self.item_ids(first.json()), [self.exercise.id])
        self.assertEqual(first.json()["revision"], 2)
        second = self.add_item(list_id, self.other_exercise.id)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(
            self.item_ids(second.json()), [self.exercise.id, self.other_exercise.id]
        )
        self.assertEqual([item["position"] for item in second.json()["items"]], [1, 2])

        reordered = self.put(
            self.teacher_client,
            f"{self.list_path(list_id)}/items",
            {"exercise_ids": [self.other_exercise.id, self.exercise.id]},
        )
        self.assertEqual(reordered.status_code, 200, reordered.content)
        self.assertEqual(
            self.item_ids(reordered.json()), [self.other_exercise.id, self.exercise.id]
        )
        self.assertEqual(
            [item["position"] for item in reordered.json()["items"]], [1, 2]
        )

        removed = self.teacher_client.delete(
            f"{self.list_path(list_id)}/items/{self.other_exercise.id}"
        )
        self.assertEqual(removed.status_code, 200, removed.content)
        self.assertEqual(self.item_ids(removed.json()), [self.exercise.id])
        self.assertEqual(removed.json()["items"][0]["position"], 1)

    def test_items_reject_cross_offering_archived_and_duplicate_exercises(self):
        created = self.create_list()
        list_id = created["id"]
        foreign = self.add_item(list_id, self.foreign.id)
        self.assertEqual(foreign.status_code, 400, foreign.content)
        self.other_exercise.removed = True
        self.other_exercise.save(update_fields=("removed",))
        archived = self.add_item(list_id, self.other_exercise.id)
        self.assertEqual(archived.status_code, 400, archived.content)
        self.assertEqual(self.add_item(list_id, self.exercise.id).status_code, 200)
        duplicate = self.add_item(list_id, self.exercise.id)
        self.assertEqual(duplicate.status_code, 400, duplicate.content)
        duplicate_set = self.put(
            self.teacher_client,
            f"{self.list_path(list_id)}/items",
            {"exercise_ids": [self.exercise.id, self.exercise.id]},
        )
        self.assertEqual(duplicate_set.status_code, 400, duplicate_set.content)

    def test_exercise_cannot_belong_to_two_lists(self):
        first = self.create_list(title="Primeira")
        second = self.create_list(title="Segunda")
        self.assertEqual(self.add_item(first["id"], self.exercise.id).status_code, 200)
        response = self.add_item(second["id"], self.exercise.id)
        self.assertEqual(response.status_code, 400, response.content)
        replace = self.put(
            self.teacher_client,
            f"{self.list_path(second['id'])}/items",
            {"exercise_ids": [self.exercise.id]},
        )
        self.assertEqual(replace.status_code, 400, replace.content)

    def test_replace_items_accepts_empty_list(self):
        created = self.create_list()
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        cleared = self.put(
            self.teacher_client,
            f"{self.list_path(list_id)}/items",
            {"exercise_ids": []},
        )
        self.assertEqual(cleared.status_code, 200, cleared.content)
        self.assertEqual(cleared.json()["items"], [])
        self.assertEqual(cleared.json()["item_count"], 0)

    # ---------------------------------------------------------------- edição
    def test_teacher_updates_draft_and_revision_advances(self):
        created = self.create_list()
        response = self.patch(
            self.teacher_client,
            self.list_path(created["id"]),
            {"title": "Lista revisada", "expected_revision": created["revision"]},
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["title"], "Lista revisada")
        self.assertEqual(response.json()["revision"], created["revision"] + 1)
        inverted = self.patch(
            self.teacher_client,
            self.list_path(created["id"]),
            {"deadline": iso(self.now)},
        )
        self.assertEqual(inverted.status_code, 400, inverted.content)

    def test_stale_revision_is_rejected_for_edit_items_and_delete(self):
        created = self.create_list()
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        fresh = self.teacher_client.get(self.list_path(list_id)).json()
        stale = self.patch(
            self.teacher_client,
            self.list_path(list_id),
            {"title": "Concorrente", "expected_revision": created["revision"]},
        )
        self.assertEqual(stale.status_code, 409, stale.content)
        stale_items = self.put(
            self.teacher_client,
            f"{self.list_path(list_id)}/items",
            {
                "exercise_ids": [self.exercise.id],
                "expected_revision": created["revision"],
            },
        )
        self.assertEqual(stale_items.status_code, 409, stale_items.content)
        stale_delete = self.teacher_client.delete(
            f"{self.list_path(list_id)}?expected_revision={created['revision']}"
        )
        self.assertEqual(stale_delete.status_code, 409, stale_delete.content)
        self.assertTrue(ExerciseList.objects.filter(pk=list_id).exists())
        self.assertEqual(fresh["revision"], created["revision"] + 1)

    def test_delete_list_keeps_exercises(self):
        created = self.create_list()
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        deleted = self.teacher_client.delete(
            f"{self.list_path(list_id)}?expected_revision=2"
        )
        self.assertEqual(deleted.status_code, 204, deleted.content)
        self.assertFalse(ExerciseList.objects.filter(pk=list_id).exists())
        self.assertFalse(
            ExerciseListItem.objects.filter(exercise_list_id=list_id).exists()
        )
        self.assertTrue(LegacyExercise.objects.filter(pk=self.exercise.id).exists())

    # ---------------------------------------------------------------- publicação
    def test_publish_applies_common_dates_only_to_list_exercises(self):
        created = self.create_list()
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        self.add_item(list_id, self.other_exercise.id)
        outside_before = (
            LegacyExercise.objects.get(pk=self.outside.pk).open_date,
            LegacyExercise.objects.get(pk=self.outside.pk).deadline,
        )
        response = self.publish(list_id, expected=created["revision"] + 2)
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["state"], "published")
        self.assertIsNotNone(payload["published_at"])
        self.assertEqual(payload["item_count"], 2)
        self.assertEqual(payload["revision"], created["revision"] + 3)
        self.assert_dates_applied(payload, self.exercise)
        self.assert_dates_applied(payload, self.other_exercise)
        outside = LegacyExercise.objects.get(pk=self.outside.pk)
        self.assertEqual((outside.open_date, outside.deadline), outside_before)

    def test_publish_locks_list_and_member_exercises(self):
        created = self.create_list()
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        self.add_item(list_id, self.other_exercise.id)
        with CaptureQueriesContext(connection) as queries:
            response = self.publish(list_id)
        self.assertEqual(response.status_code, 200, response.content)
        locking = [
            query["sql"]
            for query in queries.captured_queries
            if "FOR UPDATE" in query["sql"]
        ]
        self.assertGreaterEqual(len(locking), 2)

    def test_invalid_item_prevents_all_date_changes(self):
        created = self.create_list()
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        self.add_item(list_id, self.other_exercise.id)
        before = (
            LegacyExercise.objects.get(pk=self.exercise.pk).open_date,
            LegacyExercise.objects.get(pk=self.exercise.pk).deadline,
        )
        self.other_exercise.removed = True
        self.other_exercise.save(update_fields=("removed",))
        response = self.publish(list_id, expected=created["revision"] + 2)
        self.assertEqual(response.status_code, 400, response.content)
        after = (
            LegacyExercise.objects.get(pk=self.exercise.pk).open_date,
            LegacyExercise.objects.get(pk=self.exercise.pk).deadline,
        )
        self.assertEqual(before, after)
        self.assertEqual(
            ExerciseList.objects.get(pk=list_id).state, ExerciseList.State.DRAFT
        )

    def test_publish_rejects_stale_revision_and_keeps_dates(self):
        created = self.create_list()
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        before = (
            LegacyExercise.objects.get(pk=self.exercise.pk).open_date,
            LegacyExercise.objects.get(pk=self.exercise.pk).deadline,
        )
        updated = self.patch(
            self.teacher_client,
            self.list_path(list_id),
            {"deadline": iso(self.now + timedelta(days=9))},
        )
        self.assertEqual(updated.status_code, 200, updated.content)
        stale = self.publish(list_id, expected=created["revision"] + 1)
        self.assertEqual(stale.status_code, 409, stale.content)
        after = (
            LegacyExercise.objects.get(pk=self.exercise.pk).open_date,
            LegacyExercise.objects.get(pk=self.exercise.pk).deadline,
        )
        self.assertEqual(before, after)
        self.assertEqual(
            ExerciseList.objects.get(pk=list_id).state, ExerciseList.State.DRAFT
        )

    def test_second_publish_and_edits_after_publish_are_rejected(self):
        created = self.create_list()
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        first = self.publish(list_id)
        self.assertEqual(first.status_code, 200, first.content)
        again = self.publish(list_id, expected=first.json()["revision"])
        self.assertEqual(again.status_code, 409, again.content)
        self.assertEqual(
            self.patch(
                self.teacher_client,
                self.list_path(list_id),
                {"title": "Depois", "expected_revision": first.json()["revision"]},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.add_item(
                list_id, self.other_exercise.id, expected=first.json()["revision"]
            ).status_code,
            409,
        )

    def test_publish_rejects_empty_and_archived_lists(self):
        created = self.create_list()
        empty = self.publish(created["id"])
        self.assertEqual(empty.status_code, 400, empty.content)
        list_id = created["id"]
        self.add_item(list_id, self.exercise.id)
        self.exercise.removed = True
        self.exercise.save(update_fields=("removed",))
        archived = self.publish(list_id)
        self.assertEqual(archived.status_code, 400, archived.content)
        self.assertEqual(
            ExerciseList.objects.get(pk=list_id).state, ExerciseList.State.DRAFT
        )

    # ---------------------------------------------------------------- aluno
    def test_student_sees_only_published_lists_with_exercises(self):
        draft = self.create_list(title="Rascunho")
        self.add_item(draft["id"], self.exercise.id)
        visible = self.student_client.get(self.lists_path())
        self.assertEqual(visible.status_code, 200)
        self.assertEqual(visible.json(), [])
        self.assertEqual(
            self.student_client.get(self.list_path(draft["id"])).status_code, 404
        )
        published = self.create_list(title="Publicada")
        self.add_item(published["id"], self.other_exercise.id)
        response = self.publish(published["id"])
        self.assertEqual(response.status_code, 200, response.content)
        visitor = self.student_client.get(self.lists_path())
        self.assertEqual(visitor.status_code, 200)
        self.assertEqual([item["title"] for item in visitor.json()], ["Publicada"])
        payload = visitor.json()[0]
        self.assertEqual(payload["state"], "published")
        self.assertEqual(self.item_ids(payload), [self.other_exercise.id])
        self.assertIn("deadline", payload)
        self.assertEqual(
            self.student_client.get(self.list_path(published["id"])).status_code, 200
        )

    def test_monitor_reads_only_published_lists(self):
        draft = self.create_list(title="Rascunho do professor")
        self.assertEqual(self.monitor_client.get(self.lists_path()).json(), [])
        self.assertEqual(
            self.monitor_client.get(self.list_path(draft["id"])).status_code, 404
        )

    def test_teacher_lists_include_drafts_and_published(self):
        draft = self.create_list(title="Rascunho")
        published = self.create_list(title="Publicada")
        self.add_item(published["id"], self.exercise.id)
        self.publish(published["id"])
        response = self.teacher_client.get(self.lists_path())
        self.assertEqual(response.status_code, 200)
        titles = [item["title"] for item in response.json()]
        self.assertEqual(sorted(titles), sorted(["Rascunho", "Publicada"]))
        self.assertIn(draft["id"], [item["id"] for item in response.json()])
