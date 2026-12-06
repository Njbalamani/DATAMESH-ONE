from django.db import models
from django.utils import timezone

from apps.catalog.models import Dataset
from apps.organizations.models import Organization


class LineageNode(models.Model):
    DATASET = "DATASET"
    COLUMN = "COLUMN"
    PIPELINE = "PIPELINE"
    NODE_TYPES = [(DATASET, "Dataset"), (COLUMN, "Column"), (PIPELINE, "Pipeline")]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="lineage_nodes")
    node_type = models.CharField(max_length=20, choices=NODE_TYPES)
    name = models.CharField(max_length=255)
    dataset = models.ForeignKey(
        Dataset, null=True, blank=True, on_delete=models.CASCADE, related_name="lineage_nodes"
    )
    pipeline = models.ForeignKey(
        "pipelines.Pipeline", null=True, blank=True, on_delete=models.CASCADE, related_name="lineage_nodes"
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["dataset", "node_type"], name="uniq_dataset_node"),
            models.UniqueConstraint(fields=["pipeline", "node_type"], name="uniq_pipeline_node"),
        ]

    def __str__(self):
        return f"{self.node_type}: {self.name}"


class LineageEdge(models.Model):
    FOREIGN_KEY = "FOREIGN_KEY"
    TRANSFORMATION = "TRANSFORMATION"
    EDGE_TYPES = [
        (FOREIGN_KEY, "Foreign Key"),
        (TRANSFORMATION, "Transformation"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="lineage_edges")
    source = models.ForeignKey(LineageNode, on_delete=models.CASCADE, related_name="outgoing_edges")
    target = models.ForeignKey(LineageNode, on_delete=models.CASCADE, related_name="incoming_edges")
    edge_type = models.CharField(max_length=30, choices=EDGE_TYPES)
    description = models.CharField(max_length=300, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="lineage_edges"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["source", "target", "edge_type"], name="uniq_lineage_edge")
        ]

    def __str__(self):
        return f"{self.source.name} -> {self.target.name} ({self.edge_type})"
