from datetime import timedelta

from django.utils import timezone

from apps.alerts.models import Alert
from apps.alerts.services import create_alert, resolve_alert
from apps.catalog.models import Dataset
from apps.governance.models import AccessRequest
from apps.pipelines.models import Pipeline, PipelineExecution
from apps.profiling.models import DataProfile
from apps.quality.models import QualityRule, QualityRun
from apps.sources.models import DataConnection, DataSource


def run_monitoring_checks():
    now = timezone.now()
    day_ago = now - timedelta(hours=24)
    created = 0
    resolved = 0

    connections = DataConnection.objects.select_related("data_source__organization").all()
    for connection in connections:
        source = connection.data_source
        org = source.organization
        key = f"connection:{connection.id}"
        if connection.status == DataConnection.STATUS_FAILED:
            _, was_created = create_alert(
                org,
                f"Connection failed: {source.name}",
                connection.last_test_message or "The data source connection is failing health checks.",
                Alert.CONNECTION_FAILURE,
                Alert.HIGH,
                dedup_key=key,
                source=source,
            )
            created += int(was_created)
        elif connection.status == DataConnection.STATUS_OK:
            resolved += int(resolve_alert(org, key))

    rules = QualityRule.objects.select_related("dataset__organization").filter(is_active=True)
    for rule in rules:
        latest = rule.runs.order_by("-started_at").first()
        if not latest:
            continue
        key = f"quality:{rule.id}"
        org = rule.dataset.organization
        if latest.status in (QualityRun.STATUS_FAILED, QualityRun.STATUS_WARNING, QualityRun.STATUS_ERROR):
            severity = {
                QualityRule.LOW: Alert.LOW,
                QualityRule.MEDIUM: Alert.MEDIUM,
                QualityRule.HIGH: Alert.HIGH,
                QualityRule.CRITICAL: Alert.CRITICAL,
            }.get(rule.severity, Alert.MEDIUM)
            _, was_created = create_alert(
                org,
                f"Quality rule failed: {rule.name}",
                f"Latest score {latest.score:.1f}% is below the {rule.threshold:.1f}% threshold on {rule.dataset.name}.",
                Alert.QUALITY_FAILURE,
                severity,
                dedup_key=key,
                dataset=rule.dataset,
            )
            created += int(was_created)
        elif latest.status == QualityRun.STATUS_PASSED:
            resolved += int(resolve_alert(org, key))

    pipelines = Pipeline.objects.select_related("organization").all()
    for pipeline in pipelines:
        latest = pipeline.executions.order_by("-id").first()
        if not latest:
            continue
        key = f"pipeline:{pipeline.id}"
        if latest.status == PipelineExecution.STATUS_FAILED:
            _, was_created = create_alert(
                pipeline.organization,
                f"Pipeline failed: {pipeline.name}",
                latest.error_message or "The most recent pipeline execution failed.",
                Alert.PIPELINE_FAILURE,
                Alert.HIGH,
                dedup_key=key,
                pipeline=pipeline,
            )
            created += int(was_created)
        elif latest.status == PipelineExecution.STATUS_SUCCESS:
            resolved += int(resolve_alert(pipeline.organization, key))

    pending_cutoff = now - timedelta(hours=48)
    pending_requests = AccessRequest.objects.select_related("dataset__organization").filter(
        status=AccessRequest.STATUS_PENDING, created_at__lt=pending_cutoff
    )
    for access_request in pending_requests:
        key = f"access:{access_request.id}"
        _, was_created = create_alert(
            access_request.organization,
            f"Access request awaiting review: {access_request.dataset.name}",
            f"{access_request.requested_by} has been waiting more than 48 hours for access.",
            Alert.ACCESS_REQUEST,
            Alert.MEDIUM,
            dedup_key=key,
            dataset=access_request.dataset,
        )
        created += int(was_created)

    for dataset in Dataset.objects.select_related("organization").filter(is_active=True):
        if not dataset.freshness_column or dataset.freshness_status == "UNKNOWN":
            continue
        key = f"freshness:{dataset.id}"
        if dataset.freshness_status == "STALE":
            threshold = max(dataset.freshness_threshold_hours or 24, 1)
            age_hours = None
            if dataset.last_data_at:
                age_hours = round((now - dataset.last_data_at).total_seconds() / 3600, 1)
            severity = Alert.HIGH if age_hours and age_hours > threshold * 2 else Alert.MEDIUM
            last_seen = dataset.last_data_at.isoformat() if dataset.last_data_at else "never"
            _, was_created = create_alert(
                dataset.organization,
                f"Stale dataset: {dataset.name}",
                f"Latest data was observed at {last_seen}; the freshness threshold is {threshold}h.",
                Alert.DATA_FRESHNESS,
                severity,
                dedup_key=key,
                dataset=dataset,
            )
            created += int(was_created)
        else:
            resolved += int(resolve_alert(dataset.organization, key))

    anomalies = DataProfile.objects.select_related("dataset__organization").filter(
        profiled_at__gte=day_ago, quality_score__lt=70, status=DataProfile.STATUS_SUCCESS
    )
    for profile in anomalies:
        key = f"profile:{profile.id}"
        _, was_created = create_alert(
            profile.dataset.organization,
            f"Low quality profile: {profile.dataset.name}",
            f"Profile scored {profile.quality_score:.1f}% (rows={profile.row_count}, columns={profile.column_count}).",
            Alert.PROFILE_ANOMALY,
            Alert.HIGH if profile.quality_score < 50 else Alert.MEDIUM,
            dedup_key=key,
            dataset=profile.dataset,
        )
        created += int(was_created)

    return {"created": created, "resolved": resolved, "checked_at": now}
