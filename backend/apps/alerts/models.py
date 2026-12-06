from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.organizations.models import Organization


class Alert(models.Model):
    QUALITY_FAILURE = "QUALITY_FAILURE"
    CONNECTION_FAILURE = "CONNECTION_FAILURE"
    PIPELINE_FAILURE = "PIPELINE_FAILURE"
    PROFILE_ANOMALY = "PROFILE_ANOMALY"
    ACCESS_REQUEST = "ACCESS_REQUEST"
    SCHEMA_CHANGE = "SCHEMA_CHANGE"
    DATA_FRESHNESS = "DATA_FRESHNESS"
    SYSTEM = "SYSTEM"
    ALERT_TYPES = [
        (QUALITY_FAILURE, "Quality Failure"),
        (CONNECTION_FAILURE, "Connection Failure"),
        (PIPELINE_FAILURE, "Pipeline Failure"),
        (PROFILE_ANOMALY, "Profile Anomaly"),
        (ACCESS_REQUEST, "Access Request"),
        (SCHEMA_CHANGE, "Schema Change"),
        (DATA_FRESHNESS, "Data Freshness"),
        (SYSTEM, "System"),
    ]

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
    SEVERITIES = [(LOW, "Low"), (MEDIUM, "Medium"), (HIGH, "High"), (CRITICAL, "Critical")]

    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"
    STATUS_CHOICES = [(OPEN, "Open"), (ACKNOWLEDGED, "Acknowledged"), (RESOLVED, "Resolved")]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="alerts")
    title = models.CharField(max_length=255)
    message = models.TextField()
    alert_type = models.CharField(max_length=30, choices=ALERT_TYPES, default=SYSTEM)
    severity = models.CharField(max_length=20, choices=SEVERITIES, default=MEDIUM)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=OPEN)
    dataset = models.ForeignKey(
        "catalog.Dataset", null=True, blank=True, on_delete=models.CASCADE, related_name="alerts"
    )
    pipeline = models.ForeignKey(
        "pipelines.Pipeline", null=True, blank=True, on_delete=models.CASCADE, related_name="alerts"
    )
    source = models.ForeignKey(
        "sources.DataSource", null=True, blank=True, on_delete=models.CASCADE, related_name="alerts"
    )
    metadata = models.JSONField(default=dict, blank=True)
    dedup_key = models.CharField(max_length=200, blank=True, db_index=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="acknowledged_alerts"
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="resolved_alerts"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "dedup_key"],
                condition=models.Q(dedup_key__gt=""),
                name="uniq_open_alert_dedup",
            )
        ]

    def __str__(self):
        return f"{self.title} [{self.status}]"
