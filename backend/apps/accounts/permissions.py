from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import Role


def has_role(user, *codes):
    if not user or not user.is_authenticated:
        return False
    if user.is_super_admin:
        return True
    return user.role_code in codes


WRITE_ROLES = (
    Role.SUPER_ADMIN,
    Role.GOVERNANCE_MANAGER,
    Role.DATA_ENGINEER,
    Role.DATABASE_ADMIN,
    Role.DATA_OWNER,
)


class HasRequiredRole(BasePermission):
    def has_permission(self, request, view):
        roles = getattr(view, "required_roles", None)
        if not roles:
            return True
        return has_role(request.user, *roles)


class IsOrganizationMember(BasePermission):
    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_super_admin:
            return True
        org_id = getattr(obj, "organization_id", None)
        return org_id is not None and org_id == getattr(user, "organization_id", None)


class IsAdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return has_role(request.user, *WRITE_ROLES)


class OrganizationQuerysetMixin:
    organization_field = "organization"

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_super_admin:
            return queryset
        filter_key = self.organization_field
        return queryset.filter(**{filter_key: user.organization_id})


DATA_ACCESS_ROLES = (
    Role.SUPER_ADMIN,
    Role.GOVERNANCE_MANAGER,
    Role.DATA_ENGINEER,
    Role.DATA_ANALYST,
    Role.DATABASE_ADMIN,
    Role.DATA_OWNER,
    Role.AUDITOR,
)


def _active_permission(dataset, user, flag):
    if not user or not user.is_authenticated or user.role_id is None:
        grants = dataset.permissions.filter(user=user) if user and user.is_authenticated else dataset.permissions.none()
    else:
        grants = dataset.permissions.filter(Q(user=user) | Q(role_id=user.role_id))
    now = timezone.now()
    for grant in grants:
        if getattr(grant, flag) and (grant.expires_at is None or grant.expires_at > now):
            return True
    return False


def can_access_dataset_data(user, dataset):
    """Whether a user may read actual records of a dataset (not just metadata)."""
    if not user or not user.is_authenticated:
        return False
    if user.is_super_admin:
        return True
    if user.organization_id != dataset.organization_id:
        return False
    if user.role_code in DATA_ACCESS_ROLES:
        return True
    if dataset.owner_id == user.id:
        return True
    return _active_permission(dataset, user, "can_read")


def can_write_dataset_data(user, dataset):
    if not user or not user.is_authenticated:
        return False
    if user.is_super_admin:
        return True
    if user.organization_id != dataset.organization_id:
        return False
    if has_role(user, Role.GOVERNANCE_MANAGER, Role.DATA_ENGINEER, Role.DATABASE_ADMIN):
        return True
    if dataset.owner_id == user.id:
        return True
    return _active_permission(dataset, user, "can_write")
