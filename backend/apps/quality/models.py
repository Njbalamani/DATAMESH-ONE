from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.catalog.models import Dataset


class QualityRule(models.Model):
    NOT_NULL = "NOT_NULL"
    UNIQUE = "UNIQUE"
    RANGE = "RANGE"
    REGEX = "REGEX"
    ALLOWED_VALUES = "ALLOWED_VALUES"
    ROW_COUNT = "ROW_COUNT"
    TYPE_CHECK = "TYPE_CHECK"
    CUSTOM_SQL = "CUSTOM_SQL"
    DUPLICATE_ROWS = "DUPLICATE_ROWS"
    REFERENTIAL_INTEGRITY = "REFERENTIAL_INTEGRITY"

    RULE_TYPES = [
        (NOT_NULL, "Not Null"),
        (UNIQUE, "Unique"),
        (RANGE, "Numeric Range"),
        (REGEX, "Regex Match"),
        (ALLOWED_VALUES, "Allowed Values"),
        (ROW_COUNT, "Row Count"),
        (TYPE_CHECK, "Type Check"),
        (DUPLICATE_ROWS, "Duplicate Rows"),
        (REFERENTIAL_INTEGRITY, "Referential Integrity"),
        (CUSTOM_SQL, "Custom SQL"),
    ]

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
    SEVERITIES = [(LOW, "Low"), (MEDIUM, "Medium"), (HIGH, "High"), (CRITICAL, "Critical")]

    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="quality_rules")
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    rule_type = models.CharField(max_length=30, choices=RULE_TYPES)
    column_name = models.CharField(max_length=255, blank=True)
    config = models.JSONField(default=dict, blank=True)
    severity = models.CharField(max_length=20, choices=SEVERITIES, default=MEDIUM)
    threshold = models.FloatField(default=95.0, help_text="Minimum passing score percentage")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="created_rules"
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.rule_type})"


class QualityRun(models.Model):
    STATUS_RUNNING = "RUNNING"
    STATUS_PASSED = "PASSED"
    STATUS_WARNING = "WARNING"
    STATUS_FAILED = "FAILED"
    STATUS_ERROR = "ERROR"
    STATUS_CHOICES = [
        (STATUS_RUNNING, "Running"),
        (STATUS_PASSED, "Passed"),
        (STATUS_WARNING, "Warning"),
        (STATUS_FAILED, "Failed"),
        (STATUS_ERROR, "Error"),
    ]

    rule = models.ForeignKey(QualityRule, on_delete=models.CASCADE, related_name="runs")
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="quality_runs")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_RUNNING)
    score = models.FloatField(default=0)
    threshold = models.FloatField(default=95)
    total_rows = models.BigIntegerField(default=0)
    failing_rows = models.BigIntegerField(default=0)
    metric_value = models.FloatField(null=True, blank=True)
    message = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True)
    executed_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="quality_runs"
    )
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-started_at"]
        indexes = [models.Index(fields=["dataset", "-started_at"])]

    def __str__(self):
        return f"{self.rule.name}: {self.status} ({self.score:.1f}%)"


class QualityResult(models.Model):
    run = models.ForeignKey(QualityRun, on_delete=models.CASCADE, related_name="results")
    column_name = models.CharField(max_length=255, blank=True)
    failing_rows = models.BigIntegerField(default=0)
    failing_percentage = models.FloatField(default=0)
    sample_failures = models.JSONField(default=list, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.column_name or 'dataset'}: {self.failing_rows} failing"
