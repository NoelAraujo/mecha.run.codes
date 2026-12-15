from dataclasses import dataclass

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from rest_framework.permissions import BasePermission

from .models import LegacyAlert, LegacyEnrollment, LegacySubmission, LegacyUser


class IsInstitutionAdmin(BasePermission):
    def has_permission(self, request, view):
        return LegacyUser.objects.filter(
            email=request.user.get_username(), confirmed=True, type__gte=3
        ).exists()


def is_admin_account(account: LegacyUser) -> bool:
    return account.type >= 3


def visible_alerts(account: LegacyUser):
    alerts = LegacyAlert.objects.select_related("offering", "user")
    if is_admin_account(account):
        return alerts
    matching_enrollment = LegacyEnrollment.objects.filter(
        user_id=account.id,
        offering_id=OuterRef("offering_id"),
        role=OuterRef("recipients"),
    ).exclude(banned=True)
    return alerts.filter(valid__gte=timezone.localdate()).filter(
        Q(offering_id__isnull=True, recipients=account.type)
        | Q(Exists(matching_enrollment))
    )


@dataclass(frozen=True)
class OfferingAccess:
    email: str
    role: int | None
    is_admin: bool = False
    user_id: int | None = None

    @classmethod
    def for_account(cls, account: LegacyUser, offering_id: int):
        if not account.confirmed:
            return cls(account.email, None, user_id=account.id)
        if account.type >= 3:
            return cls(account.email, None, is_admin=True, user_id=account.id)
        role = (
            LegacyEnrollment.objects.filter(
                user_id=account.id, offering_id=offering_id
            )
            .exclude(banned=True)
            .values_list("role", flat=True)
            .first()
        )
        return cls(account.email, role, user_id=account.id)

    def can_read_offering(self) -> bool:
        return self.is_admin or self.role in (0, 1, 2)

    def can_manage_offering(self) -> bool:
        return self.is_admin or self.role in (1, 2)

    def can_read_submission(self, submission: LegacySubmission) -> bool:
        if self.can_manage_offering():
            return True
        if self.role != 0:
            return False
        if self.user_id is not None and getattr(submission, "user_id", None) is not None:
            return submission.user_id == self.user_id
        return submission.user_email_id == self.email
