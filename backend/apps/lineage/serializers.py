from rest_framework import serializers

from .models import LineageEdge, LineageNode


class LineageNodeSerializer(serializers.ModelSerializer):
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    pipeline_name = serializers.CharField(source="pipeline.name", read_only=True)

    class Meta:
        model = LineageNode
        fields = [
            "id", "organization", "node_type", "name", "dataset", "dataset_name",
            "pipeline", "pipeline_name", "metadata", "created_at",
        ]
        read_only_fields = ["created_at"]


class LineageEdgeSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source="source.name", read_only=True)
    target_name = serializers.CharField(source="target.name", read_only=True)

    class Meta:
        model = LineageEdge
        fields = [
            "id", "organization", "source", "source_name", "target", "target_name",
            "edge_type", "description", "metadata", "created_by", "created_at",
        ]
        read_only_fields = ["organization", "created_by", "created_at"]
