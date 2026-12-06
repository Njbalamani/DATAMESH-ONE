from datetime import timedelta

from django.db.models import Avg, Count, OuterRef, Subquery, Sum
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.alerts.models import Alert
from apps.audit.models import AuditLog
from apps.catalog.models import Dataset, DatasetColumn, SchemaVersion
from apps.lineage.models import LineageEdge, LineageNode
from apps.pipelines.models import Pipeline, PipelineExecution
from apps.profiling.models import DataProfile
from apps.quality.models import QualityRule, QualityRun
from apps.sources.models import DataConnection, DataSource


def _scoped(request, queryset, field="organization"):
    if request.user.is_super_admin:
        return queryset
    return queryset.filter(**{field: request.user.organization})


class AnalyticsBaseView(APIView):
    permission_classes = [IsAuthenticated]


class OverviewView(AnalyticsBaseView):
    def get(self, request):
        datasets = _scoped(request, Dataset.objects.all())
        profiles = _scoped(request, DataProfile.objects.all(), "dataset__organization")
        rules = _scoped(request, QualityRule.objects.all(), "dataset__organization")
        runs = _scoped(request, QualityRun.objects.all(), "dataset__organization")
        alerts = _scoped(request, Alert.objects.all())

        latest_profile = DataProfile.objects.filter(dataset=OuterRef("pk")).order_by("-profiled_at")
        annotated = datasets.annotate(latest_score=Subquery(latest_profile.values("quality_score")[:1]))

        cutoff = timezone.now() - timedelta(days=30)
        quality_by_status = {
            row["status"]: row["count"]
            for row in runs.filter(started_at__gte=cutoff).values("status").annotate(count=Count("id"))
        }

        return Response(
            {
                "datasets": datasets.count(),
                "columns": _scoped(request, DatasetColumn.objects.all(), "dataset__organization").count(),
                "data_sources": _scoped(request, DataSource.objects.all()).count(),
                "pipelines": _scoped(request, Pipeline.objects.all()).count(),
                "quality_rules": rules.count(),
                "quality_runs_30d": runs.filter(started_at__gte=cutoff).count(),
                "open_alerts": alerts.filter(status__in=[Alert.OPEN, Alert.ACKNOWLEDGED]).count(),
                "critical_alerts": alerts.filter(
                    status__in=[Alert.OPEN, Alert.ACKNOWLEDGED], severity=Alert.CRITICAL
                ).count(),
                "total_rows": datasets.aggregate(total=Sum("row_count"))["total"] or 0,
                "avg_quality_score": round(annotated.aggregate(avg=Avg("latest_score"))["avg"] or 0, 2),
                "profiles": profiles.count(),
                "datasets_by_domain": {
                    row["domain"]: row["count"]
                    for row in datasets.values("domain").annotate(count=Count("id")).order_by("-count")
                },
                "sources_by_type": {
                    row["source_type"]: row["count"]
                    for row in _scoped(request, DataSource.objects.all()).values("source_type").annotate(count=Count("id"))
                },
                "quality_by_status": quality_by_status,
                "alerts_by_severity": {
                    row["severity"]: row["count"]
                    for row in alerts.filter(status__in=[Alert.OPEN, Alert.ACKNOWLEDGED])
                    .values("severity")
                    .annotate(count=Count("id"))
                },
                "stale_datasets": datasets.filter(freshness_status="STALE").count(),
                "freshness_configured": datasets.exclude(freshness_column="").count(),
                "schema_changes_30d": _scoped(
                    request, SchemaVersion.objects.all(), "dataset__organization"
                ).filter(created_at__gte=cutoff).count(),
                "lineage_nodes": _scoped(request, LineageNode.objects.all()).count(),
                "lineage_edges": _scoped(request, LineageEdge.objects.all()).count(),
            }
        )


class QualityTrendView(AnalyticsBaseView):
    def get(self, request):
        days = int(request.query_params.get("days", 30))
        cutoff = timezone.now() - timedelta(days=days)
        profiles = _scoped(request, DataProfile.objects.all(), "dataset__organization").filter(
            profiled_at__gte=cutoff, status=DataProfile.STATUS_SUCCESS
        )
        rows = (
            profiles.values("profiled_at__date")
            .annotate(avg_score=Avg("quality_score"), runs=Count("id"), avg_completeness=Avg("completeness"))
            .order_by("profiled_at__date")
        )
        return Response(
            {
                "results": [
                    {
                        "date": row["profiled_at__date"],
                        "avg_score": round(row["avg_score"] or 0, 2),
                        "avg_completeness": round(row["avg_completeness"] or 0, 2),
                        "runs": row["runs"],
                    }
                    for row in rows
                ]
            }
        )


class SourceHealthView(AnalyticsBaseView):
    def get(self, request):
        connections = _scoped(request, DataConnection.objects.select_related("data_source"), "data_source__organization")
        by_status = {row["status"]: row["count"] for row in connections.values("status").annotate(count=Count("id"))}
        results = [
            {
                "id": connection.data_source_id,
                "name": connection.data_source.name,
                "type": connection.data_source.source_type,
                "status": connection.status,
                "last_tested_at": connection.last_tested_at,
                "message": connection.last_test_message,
            }
            for connection in connections
        ]
        return Response({"by_status": by_status, "results": results})


class StorageView(AnalyticsBaseView):
    def get(self, request):
        datasets = _scoped(request, Dataset.objects.select_related("data_source"), "organization")
        by_source = (
            datasets.values("data_source__id", "data_source__name", "data_source__source_type")
            .annotate(datasets=Count("id"), rows=Sum("row_count"), columns=Sum("column_count"))
            .order_by("-rows")
        )
        top_datasets = datasets.order_by("-row_count").values("id", "name", "row_count", "column_count")[:10]
        return Response(
            {
                "by_source": [
                    {
                        "source_id": row["data_source__id"],
                        "source_name": row["data_source__name"],
                        "source_type": row["data_source__source_type"],
                        "datasets": row["datasets"],
                        "rows": row["rows"] or 0,
                        "columns": row["columns"] or 0,
                    }
                    for row in by_source
                ],
                "top_datasets": list(top_datasets),
            }
        )


class PiiView(AnalyticsBaseView):
    def get(self, request):
        columns = _scoped(request, DatasetColumn.objects.select_related("dataset"), "dataset__organization")
        pii = columns.filter(is_pii=True)
        by_dataset = (
            pii.values("dataset__id", "dataset__name")
            .annotate(pii_columns=Count("id"))
            .order_by("-pii_columns")[:20]
        )
        by_sensitivity = {
            row["sensitivity"]: row["count"] for row in columns.values("sensitivity").annotate(count=Count("id"))
        }
        return Response(
            {
                "total_columns": columns.count(),
                "pii_columns": pii.count(),
                "datasets_with_pii": pii.values("dataset_id").distinct().count(),
                "by_dataset": [
                    {"dataset_id": row["dataset__id"], "dataset_name": row["dataset__name"], "pii_columns": row["pii_columns"]}
                    for row in by_dataset
                ],
                "by_sensitivity": by_sensitivity,
            }
        )


class PipelineSummaryView(AnalyticsBaseView):
    def get(self, request):
        executions = _scoped(request, PipelineExecution.objects.all(), "pipeline__organization")
        cutoff = timezone.now() - timedelta(days=30)
        recent = executions.filter(started_at__gte=cutoff)
        return Response(
            {
                "total": executions.count(),
                "last_30d": recent.count(),
                "by_status": {row["status"]: row["count"] for row in executions.values("status").annotate(count=Count("id"))},
                "avg_duration_ms": round(recent.aggregate(avg=Avg("duration_ms"))["avg"] or 0, 1),
                "rows_written_30d": recent.aggregate(total=Sum("rows_written"))["total"] or 0,
            }
        )


class ActivityView(AnalyticsBaseView):
    def get(self, request):
        logs = _scoped(request, AuditLog.objects.all())
        cutoff = timezone.now() - timedelta(days=7)
        recent = logs.filter(created_at__gte=cutoff)
        by_day = recent.values("created_at__date").annotate(count=Count("id")).order_by("created_at__date")
        latest = logs.select_related("user")[:20]
        return Response(
            {
                "by_day": [{"date": row["created_at__date"], "count": row["count"]} for row in by_day],
                "latest": [
                    {
                        "id": log.id,
                        "user": log.user.username if log.user else "anonymous",
                        "action": log.action,
                        "path": log.path,
                        "status_code": log.status_code,
                        "created_at": log.created_at,
                    }
                    for log in latest
                ],
            }
        )


class SchemaChangesView(AnalyticsBaseView):
    def get(self, request):
        days = int(request.query_params.get("days", 30))
        cutoff = timezone.now() - timedelta(days=days)
        versions = (
            _scoped(request, SchemaVersion.objects.select_related("dataset", "created_by"), "dataset__organization")
            .filter(created_at__gte=cutoff)
            .order_by("-created_at")
        )
        results = []
        for version in versions[:200]:
            previous = (
                SchemaVersion.objects.filter(dataset=version.dataset, version__lt=version.version)
                .order_by("-version")
                .first()
            )
            before = {c["name"]: c for c in (previous.columns_snapshot if previous else [])}
            after = {c["name"]: c for c in version.columns_snapshot}
            results.append(
                {
                    "dataset_id": version.dataset_id,
                    "dataset_name": version.dataset.name,
                    "version": version.version,
                    "previous_version": previous.version if previous else None,
                    "created_at": version.created_at,
                    "created_by": version.created_by.display_name if version.created_by else None,
                    "added": sorted(set(after) - set(before)),
                    "removed": sorted(set(before) - set(after)),
                    "type_changed": sorted(
                        name for name in set(before) & set(after)
                        if before[name].get("data_type") != after[name].get("data_type")
                    ),
                }
            )
        return Response(
            {
                "days": days,
                "total": versions.count(),
                "datasets_changed": versions.values("dataset_id").distinct().count(),
                "results": results,
            }
        )


class FreshnessView(AnalyticsBaseView):
    def get(self, request):
        datasets = _scoped(request, Dataset.objects.all()).exclude(freshness_column="")
        now = timezone.now()
        by_status = {row["freshness_status"]: row["count"] for row in datasets.values("freshness_status").annotate(count=Count("id"))}
        results = []
        for dataset in datasets.order_by("freshness_status", "name")[:200]:
            age_hours = None
            if dataset.last_data_at:
                age_hours = round(max((now - dataset.last_data_at).total_seconds() / 3600, 0), 1)
            results.append(
                {
                    "dataset_id": dataset.id,
                    "dataset_name": dataset.name,
                    "freshness_column": dataset.freshness_column,
                    "threshold_hours": dataset.freshness_threshold_hours,
                    "last_data_at": dataset.last_data_at,
                    "freshness_checked_at": dataset.freshness_checked_at,
                    "freshness_status": dataset.freshness_status,
                    "age_hours": age_hours,
                }
            )
        return Response(
            {
                "configured": datasets.count(),
                "stale": datasets.filter(freshness_status="STALE").count(),
                "fresh": datasets.filter(freshness_status="FRESH").count(),
                "unknown": datasets.filter(freshness_status="UNKNOWN").count(),
                "by_status": by_status,
                "results": results,
            }
        )


class LineageStatsView(AnalyticsBaseView):
    def get(self, request):
        nodes = _scoped(request, LineageNode.objects.select_related("dataset"), "organization")
        edges = _scoped(request, LineageEdge.objects.all(), "organization")
        by_node_type = {row["node_type"]: row["count"] for row in nodes.values("node_type").annotate(count=Count("id"))}
        by_edge_type = {row["edge_type"]: row["count"] for row in edges.values("edge_type").annotate(count=Count("id"))}
        dataset_nodes = (
            nodes.filter(dataset__isnull=False)
            .annotate(
                incoming=Count("incoming_edges", distinct=True),
                outgoing=Count("outgoing_edges", distinct=True),
            )
            .values("dataset_id", "name", "incoming", "outgoing")
        )
        top = sorted(dataset_nodes, key=lambda row: row["incoming"] + row["outgoing"], reverse=True)[:10]
        return Response(
            {
                "nodes": nodes.count(),
                "edges": edges.count(),
                "by_node_type": by_node_type,
                "by_edge_type": by_edge_type,
                "top_connected": [
                    {
                        "dataset_id": row["dataset_id"],
                        "name": row["name"],
                        "incoming": row["incoming"],
                        "outgoing": row["outgoing"],
                    }
                    for row in top
                    if row["incoming"] or row["outgoing"]
                ],
            }
        )


class DatasetUsageView(AnalyticsBaseView):
    def get(self, request):
        datasets = _scoped(request, Dataset.objects.all())
        annotated = datasets.annotate(
            pipeline_count=Count("downstream_pipelines", distinct=True),
            rule_count=Count("quality_rules", distinct=True),
            profile_count=Count("profiles", distinct=True),
            request_count=Count("access_requests", distinct=True),
            alert_count=Count("alerts", distinct=True),
            lineage_node_count=Count("lineage_nodes", distinct=True),
        )
        rows = annotated.order_by("-pipeline_count", "-rule_count", "-request_count")[:25]
        return Response(
            {
                "results": [
                    {
                        "dataset_id": dataset.id,
                        "dataset_name": dataset.name,
                        "domain": dataset.domain,
                        "owner": dataset.owner.display_name if dataset.owner else None,
                        "pipelines": dataset.pipeline_count,
                        "quality_rules": dataset.rule_count,
                        "profiles": dataset.profile_count,
                        "access_requests": dataset.request_count,
                        "alerts": dataset.alert_count,
                        "lineage_nodes": dataset.lineage_node_count,
                    }
                    for dataset in rows
                ]
            }
        )
