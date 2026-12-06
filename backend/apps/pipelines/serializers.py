from croniter import croniter
from django.utils import timezone
from rest_framework import serializers

from apps.catalog.models import Dataset
from services.connectors.base import safe_identifier
from .models import ExecutionLog, Pipeline, PipelineExecution, TransformationDefinition


class ExecutionLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExecutionLog
        fields = ["id", "execution", "level", "message", "created_at"]


class PipelineExecutionSerializer(serializers.ModelSerializer):
    pipeline_name = serializers.CharField(source="pipeline.name", read_only=True)
    executed_by_name = serializers.CharField(source="executed_by.display_name", read_only=True)

    class Meta:
        model = PipelineExecution
        fields = [
            "id", "pipeline", "pipeline_name", "status", "trigger", "rows_read", "rows_written",
            "error_message", "executed_by", "executed_by_name", "started_at", "finished_at", "duration_ms",
        ]
        read_only_fields = fields


class PipelineSerializer(serializers.ModelSerializer):
    source_dataset_name = serializers.CharField(source="source_dataset.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True)
    last_execution = serializers.SerializerMethodField()
    next_run_at = serializers.SerializerMethodField()

    class Meta:
        model = Pipeline
        fields = [
            "id", "organization", "name", "description", "source_dataset", "source_dataset_name",
            "output_table", "transformations", "schedule", "is_active", "created_by", "created_by_name",
            "last_run_at", "next_run_at", "last_execution", "created_at", "updated_at",
        ]
        read_only_fields = ["organization", "created_by", "last_run_at", "created_at", "updated_at"]

    def get_last_execution(self, obj):
        execution = obj.executions.order_by("-id").first()
        return PipelineExecutionSerializer(execution).data if execution else None

    def get_next_run_at(self, obj):
        if not obj.schedule or not obj.is_active:
            return None
        try:
            base = obj.last_run_at or timezone.now()
            return croniter(obj.schedule, base).get_next(type(base))
        except Exception:
            return None

    def validate_output_table(self, value):
        try:
            return safe_identifier(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc))

    def validate_schedule(self, value):
        if value:
            try:
                croniter(value, timezone.now())
            except Exception:
                raise serializers.ValidationError("Invalid cron expression.")
        return value

    def validate_source_dataset(self, value):
        request = self.context.get("request")
        if request and not request.user.is_super_admin and value.organization_id != request.user.organization_id:
            raise serializers.ValidationError("Source dataset belongs to another organization.")
        return value

    def create(self, validated_data):
        user = self.context["request"].user
        validated_data["organization"] = validated_data["source_dataset"].organization
        validated_data["created_by"] = user
        return super().create(validated_data)


class TransformationDefinitionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True)

    class Meta:
        model = TransformationDefinition
        fields = ["id", "organization", "name", "description", "steps", "created_by", "created_by_name", "created_at", "updated_at"]
        read_only_fields = ["organization", "created_by", "created_at", "updated_at"]

    def create(self, validated_data):
        validated_data["organization"] = self.context["request"].user.organization
        validated_data["created_by"] = self.context["request"].user
        return super().create(validated_data)


class RunPipelineSerializer(serializers.Serializer):
    async_run = serializers.BooleanField(default=False)
