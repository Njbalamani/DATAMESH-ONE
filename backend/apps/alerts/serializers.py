from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .models import Alert


class AlertSerializer(serializers.ModelSerializer):
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    pipeline_name = serializers.CharField(source="pipeline.name", read_only=True)
    source_name = serializers.CharField(source="source.name", read_only=True)
    acknowledged_by_name = serializers.CharField(source="acknowledged_by.display_name", read_only=True)
    resolved_by_name = serializers.CharField(source="resolved_by.display_name", read_only=True)

    class Meta:
        model = Alert
        fields = [
            "id", "title", "message", "alert_type", "severity", "status",
            "dataset", "dataset_name", "pipeline", "pipeline_name", "source", "source_name",
            "metadata", "dedup_key", "acknowledged_at", "acknowledged_by", "acknowledged_by_name",
            "resolved_at", "resolved_by", "resolved_by_name", "created_at",
        ]
        read_only_fields = fields
