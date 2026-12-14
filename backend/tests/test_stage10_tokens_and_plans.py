"""Etapa 10: tokens pessoais revogáveis, PKCE, progresso por turma e planos de publicação."""

import base64
import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core.access import OfferingAccess
from apps.core.action_plans import (
    ActionPlanApprove,
    ExerciseListPublishPlanCreate,
    plan_approval_url,
)
from apps.core.api_tokens import (
    ApiTokenDetail,
    ApiTokenListCreate,
    CliAuthorizeView,
    CliTokenExchangeView,
    OfferingProgressView,
    is_loopback_redirect,
    verify_pkce_s256,
)
from apps.core.models import ActionPlan, ApiToken, CliAuthCode, ExerciseList
from apps.core.token_auth import (
    VALID_TOKEN_SCOPES,
    BearerTokenAuthentication,
    check_token_scope,
    generate_api_token,
    hash_secret,
)


def _req(method: str, path: str, data=None, *, auth_header: str = "", user=None):
    factory = APIRequestFactory()
    extra = {"HTTP_AUTHORIZATION": auth_header} if auth_header else {}
    req = getattr(factory, method)(
        path, data if data is not None else {}, format="json", **extra
    )
    if user is not None:
        force_authenticate(req, user=user)
    return req


class TokenAuthAndPkceTests(SimpleTestCase):
    def test_generate_and_hash_secret_and_scopes(self):
        raw, prefix, digest = generate_api_token()
        self.assertTrue(raw.startswith("rc_"))
        self.assertEqual(raw[:12], prefix)
        self.assertEqual(hash_secret(raw), digest)
        self.assertNotEqual(raw, digest)
        self.assertEqual(
            VALID_TOKEN_SCOPES, ("read", "drafts:write", "validate", "publish")
        )

    def test_pkce_s256_and_loopback_redirect_validation(self):
        verifier = "verifier-with-enough-entropy-0123456789abcdef"
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        self.assertTrue(verify_pkce_s256(verifier, challenge))
        self.assertFalse(verify_pkce_s256(verifier + "x", challenge))
        self.assertFalse(verify_pkce_s256("short", challenge))

        self.assertTrue(is_loopback_redirect("http://127.0.0.1:43123/callback"))
        self.assertTrue(is_loopback_redirect("http://localhost:8765/callback"))
        self.assertFalse(is_loopback_redirect("https://evil.example/callback"))
        self.assertFalse(is_loopback_redirect("http://127.0.0.1.evil.example/callback"))

    def test_bearer_authentication_validates_active_token_and_rejects_revoked(self):
        raw, prefix, digest = generate_api_token()
        token_record = SimpleNamespace(
            pk=1,
            user_email="prof@example.invalid",
            prefix=prefix,
            token_hash=digest,
            scopes=["read", "drafts:write"],
            expires_at=timezone.now() + timedelta(days=7),
            revoked_at=None,
            last_used_at=None,
            save=MagicMock(),
        )
        auth = BearerTokenAuthentication()
        req = _req("get", "/api/v1/offerings", auth_header=f"Bearer {raw}")
        with (
            patch("apps.core.token_auth.ApiToken.objects.filter") as mock_filter,
            patch("apps.core.token_auth.LegacyUser.objects.filter") as mock_users,
        ):
            mock_filter.return_value.filter.return_value.first.return_value = (
                token_record
            )
            mock_users.return_value.exists.return_value = True
            principal, token = auth.authenticate(req)
        self.assertEqual(principal.get_username(), "prof@example.invalid")
        self.assertTrue(principal.is_authenticated)
        self.assertEqual(token, token_record)

        revoked_req = _req("get", "/api/v1/offerings", auth_header=f"Bearer {raw}")
        with patch("apps.core.token_auth.ApiToken.objects.filter") as mock_filter:
            mock_filter.return_value.filter.return_value.first.return_value = None
            with self.assertRaises(AuthenticationFailed):
                auth.authenticate(revoked_req)

    def test_scope_enforcement_blocks_write_or_publish_for_readonly_token(self):
        readonly = SimpleNamespace(scopes=["read"])
        draft_writer = SimpleNamespace(scopes=["read", "drafts:write"])
        publisher = SimpleNamespace(scopes=["read", "drafts:write", "publish"])

        check_token_scope(readonly, "GET", "/api/v1/offerings")
        with self.assertRaises(PermissionDenied):
            check_token_scope(readonly, "POST", "/api/v1/offerings/1/exercises")

        check_token_scope(draft_writer, "POST", "/api/v1/offerings/1/exercises")
        with self.assertRaises(PermissionDenied):
            check_token_scope(draft_writer, "POST", "/api/v1/exercise-lists/5/publish")
        with self.assertRaises(PermissionDenied):
            check_token_scope(draft_writer, "POST", "/api/v1/action-plans/abc/approve")

        check_token_scope(publisher, "POST", "/api/v1/exercise-lists/5/publish")
        check_token_scope(publisher, "POST", "/api/v1/action-plans/abc/approve")

    def test_models_tables_exist_in_orm(self):
        self.assertEqual(ApiToken._meta.db_table, "api_tokens")
        self.assertEqual(CliAuthCode._meta.db_table, "cli_auth_codes")
        self.assertEqual(ActionPlan._meta.db_table, "action_plans")

    def test_token_views_and_cli_views_are_instantiable(self):
        self.assertIsNotNone(ApiTokenListCreate.as_view())
        self.assertIsNotNone(ApiTokenDetail.as_view())
        self.assertIsNotNone(CliAuthorizeView.as_view())
        self.assertIsNotNone(CliTokenExchangeView.as_view())


class OfferingProgressAndActionPlanTests(SimpleTestCase):
    def test_offering_progress_returns_404_for_outsider(self):
        user = SimpleNamespace(
            is_authenticated=True, get_username=lambda: "x@example.invalid"
        )
        with patch.object(
            OfferingProgressView,
            "access",
            return_value=OfferingAccess(email="x@example.invalid", role=None),
        ):
            resp = OfferingProgressView.as_view()(
                _req("get", "/api/v1/offerings/3/progress", user=user), pk=3
            )
            self.assertEqual(resp.status_code, 404)

    def test_action_plan_approval_url_and_stale_revision_conflict(self):
        plan_id = uuid4()
        self.assertTrue(plan_approval_url(plan_id).endswith(f"#/planos/{plan_id}"))

        plan = SimpleNamespace(
            pk=plan_id,
            kind=ActionPlan.Kind.PUBLISH_LIST,
            offering_id=3,
            target_id=10,
            expected_revision=2,
            status=ActionPlan.Status.PENDING,
            expires_at=datetime(2099, 1, 1, tzinfo=UTC),
            save=MagicMock(),
        )
        exercise_list = SimpleNamespace(
            pk=10,
            offering_id=3,
            state=ExerciseList.State.DRAFT,
            revision=3,
        )
        user = SimpleNamespace(
            is_authenticated=True, get_username=lambda: "prof@example.invalid"
        )
        with (
            patch("apps.core.action_plans.transaction.atomic"),
            patch("apps.core.action_plans.ActionPlan.objects") as mock_plans,
            patch("apps.core.action_plans.ExerciseList.objects") as mock_lists,
            patch(
                "apps.core.action_plans.get_object_or_404",
                side_effect=[plan, exercise_list],
            ),
            patch.object(
                ActionPlanApprove,
                "access",
                return_value=OfferingAccess(email="prof@example.invalid", role=2),
            ),
        ):
            mock_plans.select_for_update.return_value = mock_plans
            mock_lists.select_for_update.return_value = mock_lists
            resp = ActionPlanApprove.as_view()(
                _req("post", f"/api/v1/action-plans/{plan_id}/approve", user=user),
                pk=plan_id,
            )
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(plan.status, ActionPlan.Status.INVALIDATED)
        self.assertIsNotNone(ExerciseListPublishPlanCreate.as_view())
