from django.db import models
from django.utils import timezone

from apps.catalog.models import Dataset


class DataProfile(models.Model):
    STATUS_RUNNING = "RUNNING"
    STATUS_SUCCESS = "SUCCESS"
    STATUS_FAILED = "FAILED"
    STATUS_CHOICES = [
        (STATUS_RUNNING, "Running"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_FAILED, "Failed"),
    ]

    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="profiles")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_RUNNING)
    row_count = models.BigIntegerField(default=0)
    column_count = models.PositiveIntegerField(default=0)
    total_cells = models.BigIntegerField(default=0)
    null_cells = models.BigIntegerField(default=0)
    duplicate_rows = models.BigIntegerField(default=0)
    completeness = models.FloatField(default=0)
    uniqueness = models.FloatField(default=0)
    validity = models.FloatField(default=0)
    consistency = models.FloatField(default=0)
    freshness = models.FloatField(default=0)
    freshness_hours = models.FloatField(null=True, blank=True)
    quality_score = models.FloatField(default=0)
    duration_ms = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True)
    profiled_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="profiles"
    )
    profiled_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-profiled_at"]

    def __str__(self):
        return f"Profile {self.dataset_id} @ {self.profiled_at:%Y-%m-%d %H:%M}"


class ColumnProfile(models.Model):
    profile = models.ForeignKey(DataProfile, on_delete=models.CASCADE, related_name="column_profiles")
    column_name = models.CharField(max_length=255)
    detected_type = models.CharField(max_length=30, blank=True)
    null_count = models.BigIntegerField(default=0)
    null_percentage = models.FloatField(default=0)
    distinct_count = models.BigIntegerField(null=True, blank=True)
    approx_distinct = models.BooleanField(default=False)
    uniqueness_ratio = models.FloatField(null=True, blank=True)
    min_value = models.CharField(max_length=255, blank=True)
    max_value = models.CharField(max_length=255, blank=True)
    mean_value = models.FloatField(null=True, blank=True)
    median_value = models.FloatField(null=True, blank=True)
    stddev_value = models.FloatField(null=True, blank=True)
    min_length = models.IntegerField(null=True, blank=True)
    max_length = models.IntegerField(null=True, blank=True)
    avg_length = models.FloatField(null=True, blank=True)
    top_values = models.JSONField(default=list, blank=True)
    histogram = models.JSONField(default=list, blank=True)
    is_pii = models.BooleanField(default=False)
    pattern = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["column_name"]
        constraints = [models.UniqueConstraint(fields=["profile", "column_name"], name="uniq_column_profile")]

    def __str__(self):
        return f"{self.column_name} ({self.detected_type})"
