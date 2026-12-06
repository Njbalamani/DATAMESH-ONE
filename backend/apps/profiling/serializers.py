from rest_framework import serializers

from .models import ColumnProfile, DataProfile


class ColumnProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = ColumnProfile
        fields = [
            "id", "profile", "column_name", "detected_type", "null_count", "null_percentage",
            "distinct_count", "approx_distinct", "uniqueness_ratio", "min_value", "max_value",
            "mean_value", "median_value", "stddev_value", "min_length", "max_length", "avg_length",
            "top_values", "histogram", "is_pii", "pattern",
        ]


class DataProfileSerializer(serializers.ModelSerializer):
    column_profiles = ColumnProfileSerializer(many=True, read_only=True)
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    profiled_by_name = serializers.CharField(source="profiled_by.display_name", read_only=True)

    class Meta:
        model = DataProfile
        fields = [
            "id", "dataset", "dataset_name", "status", "row_count", "column_count", "total_cells",
            "null_cells", "duplicate_rows", "completeness", "uniqueness", "validity", "consistency",
            "freshness", "freshness_hours", "quality_score", "duration_ms", "error_message", "profiled_by", "profiled_by_name",
            "profiled_at", "column_profiles",
        ]
        read_only_fields = [f for f in fields if f not in ("dataset",)]


class ProfileCreateSerializer(serializers.Serializer):
    dataset = serializers.IntegerField()
    async_run = serializers.BooleanField(default=False)
