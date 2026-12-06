from django.urls import path

from .views import (
    ActivityView,
    DatasetUsageView,
    FreshnessView,
    LineageStatsView,
    OverviewView,
    PiiView,
    PipelineSummaryView,
    QualityTrendView,
    SchemaChangesView,
    SourceHealthView,
    StorageView,
)

urlpatterns = [
    path("overview/", OverviewView.as_view(), name="analytics-overview"),
    path("quality-trend/", QualityTrendView.as_view(), name="analytics-quality-trend"),
    path("source-health/", SourceHealthView.as_view(), name="analytics-source-health"),
    path("storage/", StorageView.as_view(), name="analytics-storage"),
    path("pii/", PiiView.as_view(), name="analytics-pii"),
    path("pipelines/", PipelineSummaryView.as_view(), name="analytics-pipelines"),
    path("activity/", ActivityView.as_view(), name="analytics-activity"),
    path("schema-changes/", SchemaChangesView.as_view(), name="analytics-schema-changes"),
    path("freshness/", FreshnessView.as_view(), name="analytics-freshness"),
    path("lineage/", LineageStatsView.as_view(), name="analytics-lineage"),
    path("usage/", DatasetUsageView.as_view(), name="analytics-usage"),
]
