from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import patch

from django.db.models import Q
from django.http import Http404
from django.test import SimpleTestCase
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core.access import OfferingAccess
from apps.core.library import (
    LibraryCopyInput,
    PublicExerciseCopy,
    PublicExerciseDetail,
    PublicExercises,
    public_sources,
    teachable_offerings,
)
from apps.core.models import LegacyExercise
from apps.core.teaching import require_teacher
from apps.core.teaching_reuse import (
    ExerciseScheduleInput,
    available_sources,
    copy_exercise,
)

OPEN = datetime(2026, 3, 1, 12, tzinfo=UTC)
DEADLINE = OPEN + timedelta(days=7)


def exercise(**overrides):
    data = {
        "id": 7,
        "title": "Soma de dois números",
        "description": "Leia dois inteiros e imprima a soma.",
        "markdown": False,
        "offering": SimpleNamespace(
            id=3,
            course_id=2,
            course=SimpleNamespace(title="Algoritmos"),
            year=2026,
            term=2,
            classroom="Turma A",
        ),
        "case_count": 2,
        "legacyexerciseallowedfile_set": SimpleNamespace(
            all=lambda: [
                SimpleNamespace(
                    allowed_file=SimpleNamespace(id=1, name="Python", extension="py")
                )
            ]
        ),
    }
    data.update(overrides)
    return SimpleNamespace(**data)


class Recorder:
    model = LegacyExercise

    def __init__(self, result=None):
        self.calls = []
        self.result = result

    def filter(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self

    def select_related(self, *args):
        self.calls.append(("select_related", args))
        return self

    def annotate(self, **kwargs):
        self.calls.append(("annotate", kwargs))
        return self

    def prefetch_related(self, *args):
        self.calls.append(("prefetch_related", args))
        return self

    def order_by(self, *args):
        self.calls.append(("order_by", args))
        return self

    def values(self, *args):
        self.calls.append(("values", args))
        return self.result

    def select_for_update(self):
        self.calls.append(("select_for_update", ()))
        return self

    def all(self):
        self.calls.append(("all", ()))
        return self

    def get(self, **kwargs):
        self.calls.append(("get", kwargs))
        return self.result


class RecordingQuery(Recorder):
    def __init__(self, items):
        super().__init__(items)
        self.items = items

    def __getitem__(self, item):
        return self.items[item]


class ListingTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    def request(self, path, data=None, method="get"):
        request = getattr(self.factory, method)(path, data or {}, format="json")
        force_authenticate(request, user=SimpleNamespace(is_authenticated=True))
        return request

    def test_anonymous_cannot_use_the_library(self):
        for path in (
            "/api/v1/library/exercises",
            "/api/v1/library/exercises/7",
            "/api/v1/library/formats",
            "/api/v1/library/offerings",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(
            self.client.post("/api/v1/library/exercises/7/copy", {}).status_code, 403
        )

    def test_public_listing_includes_formats_and_copy_permission(self):
        account = SimpleNamespace(email="aluno@example.invalid", type=0)
        query = RecordingQuery([exercise()])
        with (
            patch.object(PublicExercises, "account", return_value=account),
            patch("apps.core.library.public_sources", return_value=query),
            patch("apps.core.library.teachable_offerings") as destinations,
        ):
            destinations.return_value.exists.return_value = True
            response = PublicExercises.as_view()(
                self.request("/api/v1/library/exercises", {"search": "soma"})
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["title"], "Soma de dois números")
        self.assertEqual(response.data[0]["source_offering"]["course"], "Algoritmos")
        self.assertEqual(response.data[0]["formats"][0]["extension"], "py")
        self.assertTrue(response.data[0]["can_copy"])
        self.assertEqual(response.data[0]["case_count"], 2)
        search_filter = query.calls[0]
        self.assertIsInstance(search_filter[0][0], Q)

    def test_listing_combines_title_and_description_search(self):
        account = SimpleNamespace(email="aluno@example.invalid", type=0)
        query = RecordingQuery([])
        with (
            patch.object(PublicExercises, "account", return_value=account),
            patch("apps.core.library.public_sources", return_value=query),
            patch("apps.core.library.teachable_offerings") as destinations,
        ):
            destinations.return_value.exists.return_value = False
            response = PublicExercises.as_view()(
                self.request("/api/v1/library/exercises", {"search": "soma"})
            )

        self.assertEqual(response.status_code, 200)
        rule = query.calls[0][0][0]
        self.assertIn("title__icontains", str(rule))
        self.assertIn("description__icontains", str(rule))

    def test_format_filter_accepts_repeated_and_comma_separated_values(self):
        account = SimpleNamespace(email="aluno@example.invalid", type=0)
        query = RecordingQuery([])
        with (
            patch.object(PublicExercises, "account", return_value=account),
            patch("apps.core.library.public_sources", return_value=query),
            patch("apps.core.library.teachable_offerings") as destinations,
            patch("apps.core.library.LegacyExerciseAllowedFile.objects") as allowed,
        ):
            destinations.return_value.exists.return_value = False
            allowed.filter.return_value.values.return_value = ["subquery"]
            response = PublicExercises.as_view()(
                self.request(
                    "/api/v1/library/exercises", {"extension": ["PY, c", ".cpp"]}
                )
            )

        self.assertEqual(response.status_code, 200)
        allowed.filter.assert_called_once_with(
            allowed_file__extension__in=["py", "c", "cpp"]
        )

    def test_offering_filter_requires_access_to_the_source_offering(self):
        account = SimpleNamespace(email="aluno@example.invalid", type=0)
        query = RecordingQuery([])
        with (
            patch.object(PublicExercises, "account", return_value=account),
            patch.object(
                PublicExercises,
                "access",
                return_value=OfferingAccess("aluno@example.invalid", None),
            ),
            patch("apps.core.library.public_sources", return_value=query),
            patch("apps.core.library.teachable_offerings") as destinations,
        ):
            destinations.return_value.exists.return_value = False
            response = PublicExercises.as_view()(
                self.request("/api/v1/library/exercises", {"offering": "3"})
            )

        self.assertEqual(response.status_code, 404)

    def test_detail_hides_exercises_that_are_not_public(self):
        class Missing(Recorder):
            def get(self, **kwargs):
                raise LegacyExercise.DoesNotExist

        query = Missing()
        with (
            patch.object(
                PublicExerciseDetail,
                "account",
                return_value=SimpleNamespace(email="aluno@example.invalid", type=0),
            ),
            patch("apps.core.library.public_sources", return_value=query),
        ):
            response = PublicExerciseDetail.as_view()(
                self.request("/api/v1/library/exercises/99"), pk=99
            )

        self.assertEqual(response.status_code, 404)


class PublicScopeTests(SimpleTestCase):
    def test_public_sources_excludes_removed_and_ghost_exercises(self):
        recorder = Recorder()
        with patch("apps.core.library.LegacyExercise.objects", recorder):
            public_sources()

        self.assertEqual(
            recorder.calls[0], ((), {"public": True, "removed": False, "ghost": False})
        )

    def test_available_sources_scopes_teachers_to_public_or_own_classes(self):
        exercises = Recorder()
        enrollments = Recorder(result="owned-offerings")
        with (
            patch("apps.core.teaching_reuse.LegacyExercise.objects", exercises),
            patch("apps.core.teaching_reuse.LegacyEnrollment.objects", enrollments),
        ):
            available_sources(OfferingAccess("professor@example.invalid", 2))

        self.assertEqual(
            enrollments.calls[0],
            (
                (),
                {
                    "user_email_id": "professor@example.invalid",
                    "role": 2,
                    "banned": False,
                },
            ),
        )
        self.assertEqual(enrollments.calls[1], ("values", ("offering_id",)))
        rule = exercises.calls[-1][0][0]
        self.assertEqual(rule.connector, Q.OR)
        self.assertIn("public", str(rule))
        self.assertIn("offering_id__in", str(rule))

    def test_admin_available_sources_does_not_query_teacher_enrollments(self):
        exercises = Recorder()
        with (
            patch("apps.core.teaching_reuse.LegacyExercise.objects", exercises),
            patch("apps.core.teaching_reuse.LegacyEnrollment.objects") as enrollments,
        ):
            available_sources(OfferingAccess("admin@example.invalid", None, True))

        enrollments.filter.assert_not_called()
        self.assertEqual(len(exercises.calls), 1)
        self.assertNotIn("public", exercises.calls[0][1])

    def test_teachable_offerings_lists_only_classes_where_the_user_teaches(self):
        offerings = Recorder()
        enrollments = Recorder(result="teacher-offerings")
        account = SimpleNamespace(email="professor@example.invalid", type=0)
        with (
            patch("apps.core.library.LegacyOffering.objects", offerings),
            patch("apps.core.library.LegacyEnrollment.objects", enrollments),
        ):
            result = teachable_offerings(account)

        self.assertIs(result, offerings)
        self.assertEqual(
            enrollments.calls[0],
            (
                (),
                {
                    "user_email_id": "professor@example.invalid",
                    "role": 2,
                    "banned": False,
                },
            ),
        )
        self.assertEqual(enrollments.calls[1], ("values", ("offering_id",)))
        self.assertEqual(offerings.calls[0][1], {"pk__in": "teacher-offerings"})

    def test_admins_may_copy_into_any_offering(self):
        offerings = Recorder()
        with patch("apps.core.library.LegacyOffering.objects", offerings):
            result = teachable_offerings(SimpleNamespace(email="admin", type=3))

        self.assertIs(result, offerings)
        self.assertEqual(offerings.calls, [("all", ())])


class CopyPermissionTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.payload = {
            "offering_id": 3,
            "open_date": OPEN.isoformat(),
            "deadline": DEADLINE.isoformat(),
            "show_before_opening": False,
        }

    def request(self, data):
        request = self.factory.post(
            "/api/v1/library/exercises/7/copy", data, format="json"
        )
        force_authenticate(request, user=SimpleNamespace(is_authenticated=True))
        return request

    def test_students_and_monitors_cannot_copy(self):
        for role in (0, 1):
            with (
                self.subTest(role=role),
                patch.object(
                    PublicExerciseCopy,
                    "access",
                    return_value=OfferingAccess("pessoa@example.invalid", role),
                ),
            ):
                response = PublicExerciseCopy.as_view()(
                    self.request(self.payload), pk=7
                )
                self.assertEqual(response.status_code, 403)

    def test_non_members_get_not_found_instead_of_forbidden(self):
        with patch.object(
            PublicExerciseCopy,
            "access",
            return_value=OfferingAccess("pessoa@example.invalid", None),
        ):
            response = PublicExerciseCopy.as_view()(self.request(self.payload), pk=7)

        self.assertEqual(response.status_code, 404)

    def test_teacher_copies_the_source_with_the_requested_schedule(self):
        access = OfferingAccess("professor@example.invalid", 2)
        created = SimpleNamespace(
            id=25,
            offering_id=3,
            title="Soma de dois números",
            description="Leia dois inteiros e imprima a soma.",
            open_date=OPEN,
            deadline=DEADLINE,
        )
        sources = object()
        offering = object()
        with (
            patch.object(PublicExerciseCopy, "access", return_value=access),
            patch("apps.core.library.get_object_or_404", return_value=offering),
            patch("apps.core.library.available_sources", return_value=sources),
            patch("apps.core.library.copy_exercise", return_value=created) as copy,
        ):
            response = PublicExerciseCopy.as_view()(self.request(self.payload), pk=7)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["id"], 25)
        copy.assert_called_once()
        args = copy.call_args.args
        self.assertIs(args[0], access)
        self.assertIs(args[1], sources)
        self.assertEqual(args[2], 7)
        self.assertIs(args[3], offering)
        self.assertEqual(args[4]["open_date"], OPEN)
        self.assertEqual(args[4]["deadline"], DEADLINE)
        self.assertFalse(args[4]["show_before_opening"])
        self.assertNotIn("offering_id", args[4])

    def test_copy_requires_a_valid_window(self):
        invalid = {**self.payload, "deadline": OPEN.isoformat()}
        with patch.object(
            PublicExerciseCopy,
            "access",
            return_value=OfferingAccess("professor@example.invalid", 2),
        ):
            response = PublicExerciseCopy.as_view()(self.request(invalid), pk=7)

        self.assertEqual(response.status_code, 400)

    def test_schedule_rejects_deadline_before_opening(self):
        form = ExerciseScheduleInput(data={"open_date": DEADLINE, "deadline": OPEN})
        self.assertFalse(form.is_valid())

    def test_copy_input_requires_a_destination_offering(self):
        form = LibraryCopyInput(data={"open_date": OPEN, "deadline": DEADLINE})
        self.assertFalse(form.is_valid())
        self.assertIn("offering_id", form.errors)


class TeacherAccessTests(SimpleTestCase):
    def test_teacher_access_allows_teacher_and_admin_only(self):
        require_teacher(OfferingAccess("professor@example.invalid", 2))
        require_teacher(OfferingAccess("admin@example.invalid", None, True))

        for role in (0, 1):
            with self.subTest(role=role), self.assertRaises(PermissionDenied):
                require_teacher(OfferingAccess("pessoa@example.invalid", role))

    def test_missing_enrollment_is_reported_as_not_found(self):
        with self.assertRaises(Http404):
            require_teacher(OfferingAccess("pessoa@example.invalid", None))


class FakeManager:
    def __init__(self):
        self.created = []
        self.filtered = []

    def create(self, **kwargs):
        self.created.append(kwargs)
        return SimpleNamespace(pk=25, **kwargs)

    def filter(self, *args, **kwargs):
        self.filtered.append((args, kwargs))
        return self


class FakeLink:
    def __init__(self, exercise, allowed_file_id):
        self.exercise = exercise
        self.allowed_file_id = allowed_file_id


class FakeAllowedFiles:
    def __init__(self, ids):
        self.ids = ids
        self.created = []

    def filter(self, **kwargs):
        return self

    def values_list(self, *args, flat=False):
        return self.ids

    def bulk_create(self, rows):
        self.created.extend(rows)


class FakeProfileManager:
    def __init__(self, profile):
        self.profile = profile
        self.created = []

    def filter(self, **kwargs):
        return self

    def first(self):
        return self.profile

    def create(self, **kwargs):
        self.created.append(kwargs)


class FakeAssetsCopy:
    calls: ClassVar[list] = []

    def __init__(self, changes):
        self.changes = changes

    def copy(self, original, exercise):
        FakeAssetsCopy.calls.append((original, exercise))


class CopyCoreTests(SimpleTestCase):
    def test_copy_preserves_content_and_copies_formats_profile_and_assets(self):
        original = SimpleNamespace(
            pk=7,
            title="Soma",
            description="Some dois inteiros.",
            type=0,
            markdown=True,
        )
        offering = SimpleNamespace(pk=3)
        access = OfferingAccess("professor@example.invalid", 2)
        sources = Recorder(result=original)
        exercises = FakeManager()
        allowed = FakeAllowedFiles([10, 11])
        FakeLink.objects = allowed
        profile = SimpleNamespace(language="py", entry_point="main.py")
        profiles = FakeProfileManager(profile)
        limits = FakeProfileManager(SimpleNamespace(max_submissions=3))
        changes = object()
        FakeAssetsCopy.calls = []

        with (
            patch("apps.core.teaching_reuse.asset_transaction") as transaction,
            patch("apps.core.teaching_reuse.get_object_or_404", return_value=original),
            patch("apps.core.teaching_reuse.LegacyExercise.objects", exercises),
            patch("apps.core.teaching_reuse.LegacyExerciseAllowedFile", FakeLink),
            patch("apps.core.teaching_reuse.ExerciseZipProfile.objects", profiles),
            patch("apps.core.teaching_reuse.ExerciseSubmissionLimit.objects", limits),
            patch("apps.core.teaching_reuse.ExerciseAssetsCopy", FakeAssetsCopy),
        ):
            transaction.return_value = nullcontext(changes)
            created = copy_exercise(
                access,
                sources,
                7,
                offering,
                {
                    "open_date": OPEN,
                    "deadline": DEADLINE,
                    "show_before_opening": True,
                },
            )

        self.assertEqual(
            exercises.created,
            [
                {
                    "offering": offering,
                    "user_email": "professor@example.invalid",
                    "title": "Soma",
                    "description": "Some dois inteiros.",
                    "type": 0,
                    "markdown": True,
                    "removed": False,
                    "ghost": False,
                    "public": False,
                    "open_date": OPEN,
                    "deadline": DEADLINE,
                    "show_before_opening": True,
                }
            ],
        )
        self.assertEqual(created.pk, 25)
        self.assertEqual(
            [(row.exercise.pk, row.allowed_file_id) for row in allowed.created],
            [(25, 10), (25, 11)],
        )
        self.assertEqual(
            profiles.created,
            [{"exercise": created, "language": "py", "entry_point": "main.py"}],
        )
        self.assertEqual(
            limits.created,
            [{"exercise": created, "max_submissions": 3}],
        )
        self.assertEqual(FakeAssetsCopy.calls, [(original, created)])

    def test_copy_rejects_a_source_outside_the_allowed_scope(self):
        class EmptySource(Recorder):
            def get(self, **kwargs):
                raise LegacyExercise.DoesNotExist

        sources = EmptySource()
        with patch("apps.core.teaching_reuse.asset_transaction") as transaction:
            transaction.return_value = nullcontext(object())
            with self.assertRaises(Http404):
                copy_exercise(
                    OfferingAccess("professor@example.invalid", 2),
                    sources,
                    99,
                    SimpleNamespace(pk=3),
                    {"open_date": OPEN, "deadline": DEADLINE},
                )
