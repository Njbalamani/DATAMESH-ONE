from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from apps.organizations.models import Organization


class Role(models.Model):
    SUPER_ADMIN = "SUPER_ADMIN"
    GOVERNANCE_MANAGER = "GOVERNANCE_MANAGER"
    DATA_ENGINEER = "DATA_ENGINEER"
    DATA_ANALYST = "DATA_ANALYST"
    DATABASE_ADMIN = "DATABASE_ADMIN"
    DATA_OWNER = "DATA_OWNER"
    AUDITOR = "AUDITOR"
    READ_ONLY = "READ_ONLY"

    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    level = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["level", "code"]

    def __str__(self):
        return self.name


class Permission(models.Model):
    code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.code


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="role_permissions")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="uniq_role_permission")]


class User(AbstractUser):
    organization = models.ForeignKey(
        Organization, null=True, blank=True, on_delete=models.SET_NULL, related_name="users"
    )
    role = models.ForeignKey(Role, null=True, blank=True, on_delete=models.SET_NULL, related_name="users")
    full_name = models.CharField(max_length=180, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    must_change_password = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    @property
    def role_code(self):
        return self.role.code if self.role_id else None

    @property
    def is_super_admin(self):
        return self.is_superuser or self.role_code == Role.SUPER_ADMIN

    @property
    def display_name(self):
        return self.full_name or self.get_full_name() or self.username
