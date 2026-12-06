from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.catalog.models import Dataset
from apps.organizations.models import Organization


class DataClassification(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="classifications")
    name = models.CharField(max_length=120)
    level = models.PositiveIntegerField(default=1, help_text="Higher is more sensitive")
    description = models.TextField(blank=True)
    color = models.CharField(max_length=20, default="#64748b")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-level", "name"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="uniq_classification_name")]

    def __str__(self):
        return self.name


class DatasetClassification(models.Model):
    dataset = models.OneToOneField(Dataset, on_delete=models.CASCADE, related_name="classification_assignment")
    classification = models.ForeignKey(DataClassification, on_delete=models.PROTECT, related_name="assignments")
    reason = models.TextField(blank=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="classification_assignments"
    )
    assigned_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-assigned_at", "-id"]

    def __str__(self):
        return f"{self.dataset.name}: {self.classification.name}"


class AccessRequest(models.Model):
    STATUS_PENDING = "PENDING"
    STATUS_APPROVED = "APPROVED"
    STATUS_REJECTED = "REJECTED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="access_requests")
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="access_requests")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="access_requests"
    )
    justification = models.TextField()
    requested_access = models.CharField(max_length=20, default="READ")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_access_requests"
    )
    review_comment = models.TextField(blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.dataset.name} - {self.requested_by} ({self.status})"


class DatasetPermission(models.Model):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="permissions")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="dataset_permissions"
    )
    role = models.ForeignKey(
        "accounts.Role", null=True, blank=True, on_delete=models.CASCADE, related_name="dataset_permissions"
    )
    can_read = models.BooleanField(default=True)
    can_write = models.BooleanField(default=False)
    can_manage = models.BooleanField(default=False)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="granted_permissions"
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["dataset", "user"], name="uniq_dataset_user_permission"),
            models.UniqueConstraint(fields=["dataset", "role"], name="uniq_dataset_role_permission"),
        ]

    def __str__(self):
        grantee = self.user or self.role
        return f"{self.dataset.name}: {grantee}"


class RetentionPolicy(models.Model):
    ACTION_DELETE = "DELETE"
    ACTION_ARCHIVE = "ARCHIVE"
    ACTION_ANONYMIZE = "ANONYMIZE"
    ACTION_CHOICES = [
        (ACTION_DELETE, "Delete"),
        (ACTION_ARCHIVE, "Archive"),
        (ACTION_ANONYMIZE, "Anonymize"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="retention_policies")
    dataset = models.OneToOneField(Dataset, on_delete=models.CASCADE, related_name="retention_policy")
    retention_days = models.PositiveIntegerField(default=365)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, default=ACTION_ARCHIVE)
    date_column = models.CharField(max_length=120, blank=True, help_text="Column used to evaluate record age")
    is_active = models.BooleanField(default=True)
    last_enforced_at = models.DateTimeField(null=True, blank=True)
    last_enforced_rows = models.BigIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="retention_policies"
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.dataset.name} ({self.retention_days}d {self.action})"
