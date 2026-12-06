from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.catalog.models import Dataset
from apps.organizations.models import Organization


class Pipeline(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="pipelines")
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    source_dataset = models.ForeignKey(
        Dataset, on_delete=models.PROTECT, related_name="downstream_pipelines"
    )
    output_table = models.CharField(max_length=120, help_text="Managed table name for pipeline output")
    transformations = models.JSONField(
        default=list,
        blank=True,
        help_text="Ordered list of steps: select_columns, rename, filter, derive",
    )
    schedule = models.CharField(max_length=100, blank=True, help_text="Cron expression, e.g. '0 2 * * *'")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_pipelines"
    )
    last_run_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="uniq_pipeline_name")]

    def __str__(self):
        return self.name


class TransformationDefinition(models.Model):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="transformation_definitions"
    )
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    steps = models.JSONField(default=list, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="transformations"
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="uniq_transformation_name")]

    def __str__(self):
        return self.name


class PipelineExecution(models.Model):
    STATUS_PENDING = "PENDING"
    STATUS_RUNNING = "RUNNING"
    STATUS_SUCCESS = "SUCCESS"
    STATUS_FAILED = "FAILED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_RUNNING, "Running"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_FAILED, "Failed"),
    ]
    TRIGGER_MANUAL = "MANUAL"
    TRIGGER_SCHEDULE = "SCHEDULE"
    TRIGGER_CHOICES = [(TRIGGER_MANUAL, "Manual"), (TRIGGER_SCHEDULE, "Schedule")]

    pipeline = models.ForeignKey(Pipeline, on_delete=models.CASCADE, related_name="executions")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    trigger = models.CharField(max_length=20, choices=TRIGGER_CHOICES, default=TRIGGER_MANUAL)
    rows_read = models.BigIntegerField(default=0)
    rows_written = models.BigIntegerField(default=0)
    error_message = models.TextField(blank=True)
    executed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="executions"
    )
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.pipeline.name} #{self.pk} {self.status}"


class ExecutionLog(models.Model):
    LEVEL_INFO = "INFO"
    LEVEL_WARNING = "WARNING"
    LEVEL_ERROR = "ERROR"
    LEVEL_CHOICES = [(LEVEL_INFO, "Info"), (LEVEL_WARNING, "Warning"), (LEVEL_ERROR, "Error")]

    execution = models.ForeignKey(PipelineExecution, on_delete=models.CASCADE, related_name="logs")
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default=LEVEL_INFO)
    message = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"[{self.level}] {self.message[:60]}"
