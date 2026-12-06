from rest_framework import serializers

from .models import QualityResult, QualityRun, QualityRule

TYPES_REQUIRING_COLUMN = {
    QualityRule.NOT_NULL,
    QualityRule.UNIQUE,
    QualityRule.RANGE,
    QualityRule.REGEX,
    QualityRule.ALLOWED_VALUES,
    QualityRule.TYPE_CHECK,
    QualityRule.REFERENTIAL_INTEGRITY,
}


class QualityResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = QualityResult
        fields = ["id", "run", "column_name", "failing_rows", "failing_percentage", "sample_failures", "details"]


class QualityRunSerializer(serializers.ModelSerializer):
    rule_name = serializers.CharField(source="rule.name", read_only=True)
    rule_type = serializers.CharField(source="rule.rule_type", read_only=True)
    severity = serializers.CharField(source="rule.severity", read_only=True)
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    executed_by_name = serializers.CharField(source="executed_by.display_name", read_only=True)
    results = QualityResultSerializer(many=True, read_only=True)

    class Meta:
        model = QualityRun
        fields = [
            "id", "rule", "rule_name", "rule_type", "severity", "dataset", "dataset_name",
            "status", "score", "threshold", "total_rows", "failing_rows", "metric_value",
            "message", "details", "executed_by", "executed_by_name",
            "started_at", "finished_at", "duration_ms", "results",
        ]
        read_only_fields = fields


class QualityRuleSerializer(serializers.ModelSerializer):
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    latest_status = serializers.SerializerMethodField()
    latest_score = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True)

    class Meta:
        model = QualityRule
        fields = [
            "id", "dataset", "dataset_name", "name", "description", "rule_type", "column_name",
            "config", "severity", "threshold", "is_active", "latest_status", "latest_score",
            "created_by", "created_by_name", "created_at", "updated_at",
        ]
        read_only_fields = ["created_by", "created_at", "updated_at"]

    def get_latest_status(self, obj):
        latest = obj.runs.order_by("-started_at").first()
        return latest.status if latest else None

    def get_latest_score(self, obj):
        latest = obj.runs.order_by("-started_at").first()
        return latest.score if latest else None

    def validate_dataset(self, value):
        request = self.context.get("request")
        if request and not request.user.is_super_admin and value.organization_id != request.user.organization_id:
            raise serializers.ValidationError("Dataset belongs to another organization.")
        return value

    def validate(self, attrs):
        dataset = attrs.get("dataset") or getattr(self.instance, "dataset", None)
        rule_type = attrs.get("rule_type") or getattr(self.instance, "rule_type", None)
        column = (attrs.get("column_name") if "column_name" in attrs else getattr(self.instance, "column_name", "")) or ""
        config = attrs.get("config") if "config" in attrs else getattr(self.instance, "config", {}) or {}
        if rule_type in TYPES_REQUIRING_COLUMN and not column:
            raise serializers.ValidationError({"column_name": "This rule type requires a column."})
        if column and dataset and not dataset.columns.filter(name=column).exists():
            raise serializers.ValidationError({"column_name": f"Column '{column}' does not exist on this dataset."})
        if rule_type == QualityRule.RANGE and config.get("min") is None and config.get("max") is None:
            raise serializers.ValidationError({"config": "Range rules require min and/or max."})
        if rule_type == QualityRule.REGEX and not config.get("pattern"):
            raise serializers.ValidationError({"config": "Regex rules require a pattern."})
        if rule_type == QualityRule.ALLOWED_VALUES and not config.get("values"):
            raise serializers.ValidationError({"config": "Allowed-values rules require values."})
        if rule_type == QualityRule.CUSTOM_SQL and not (config.get("sql") or "").strip():
            raise serializers.ValidationError({"config": "Custom SQL rules require a SELECT statement."})
        return attrs

    def create(self, validated_data):
        validated_data["created_by"] = self.context["request"].user
        return super().create(validated_data)


class RunRequestSerializer(serializers.Serializer):
    rule = serializers.IntegerField(required=False)
    dataset = serializers.IntegerField(required=False)

    def validate(self, attrs):
        if not attrs.get("rule") and not attrs.get("dataset"):
            raise serializers.ValidationError("Provide either rule or dataset.")
        return attrs
