from django.db import models
from django.utils import timezone

from apps.organizations.models import Organization
from apps.sources.models import DataSource


class Dataset(models.Model):
    DOMAINS = [
        ("SALES", "Sales"),
        ("FINANCE", "Finance"),
        ("MARKETING", "Marketing"),
        ("OPERATIONS", "Operations"),
        ("HR", "Human Resources"),
        ("CUSTOMER", "Customer"),
        ("PRODUCT", "Product"),
        ("OTHER", "Other"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="datasets")
    data_source = models.ForeignKey(DataSource, on_delete=models.CASCADE, related_name="datasets")
    name = models.CharField(max_length=255)
    schema_name = models.CharField(max_length=160, blank=True)
    table_name = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    domain = models.CharField(max_length=20, choices=DOMAINS, default="OTHER")
    owner = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="owned_datasets"
    )
    row_count = models.BigIntegerField(default=0)
    column_count = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    last_discovered_at = models.DateTimeField(null=True, blank=True)
    freshness_column = models.CharField(max_length=255, blank=True)
    freshness_threshold_hours = models.PositiveIntegerField(default=24)
    last_data_at = models.DateTimeField(null=True, blank=True)
    freshness_status = models.CharField(
        max_length=20,
        choices=[("UNKNOWN", "Unknown"), ("FRESH", "Fresh"), ("STALE", "Stale")],
        default="UNKNOWN",
    )
    freshness_checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["data_source", "schema_name", "table_name"], name="uniq_dataset_per_source"
            )
        ]

    def __str__(self):
        return self.name


class DatasetColumn(models.Model):
    SENSITIVITY_CHOICES = [
        ("PUBLIC", "Public"),
        ("INTERNAL", "Internal"),
        ("CONFIDENTIAL", "Confidential"),
        ("RESTRICTED", "Restricted"),
    ]

    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="columns")
    name = models.CharField(max_length=255)
    data_type = models.CharField(max_length=120, blank=True)
    ordinal_position = models.PositiveIntegerField(default=0)
    nullable = models.BooleanField(default=True)
    is_primary_key = models.BooleanField(default=False)
    is_foreign_key = models.BooleanField(default=False)
    is_pii = models.BooleanField(default=False)
    sensitivity = models.CharField(max_length=20, choices=SENSITIVITY_CHOICES, default="INTERNAL")
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["ordinal_position", "name"]
        constraints = [models.UniqueConstraint(fields=["dataset", "name"], name="uniq_column_per_dataset")]

    def __str__(self):
        return f"{self.dataset.name}.{self.name}"


class SchemaVersion(models.Model):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField()
    columns_snapshot = models.JSONField(default=list)
    checksum = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="schema_versions"
    )

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["dataset", "version"], name="uniq_schema_version")]

    def __str__(self):
        return f"{self.dataset.name} v{self.version}"


class DatasetTag(models.Model):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="tags")
    tag = models.CharField(max_length=60)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["tag"]
        constraints = [models.UniqueConstraint(fields=["dataset", "tag"], name="uniq_dataset_tag")]

    def __str__(self):
        return f"{self.dataset.name}: {self.tag}"
