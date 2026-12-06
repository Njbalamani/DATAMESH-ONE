import time

import pandas as pd
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Dataset, DatasetColumn, SchemaVersion
from apps.pipelines.models import ExecutionLog, PipelineExecution
from apps.sources.models import DataConnection, DataSource
from services.connectors import ManagedConnector, get_connector
from services.connectors.base import safe_identifier


def log(execution, message, level=ExecutionLog.LEVEL_INFO):
    ExecutionLog.objects.create(execution=execution, level=level, message=str(message)[:5000])


def get_managed_source(organization):
    source, _ = DataSource.objects.get_or_create(
        organization=organization,
        name="Managed Storage",
        defaults={
            "source_type": DataSource.MANAGED,
            "description": "Platform-managed storage for pipeline outputs and curated datasets.",
            "is_active": True,
        },
    )
    DataConnection.objects.get_or_create(
        data_source=source,
        defaults={
            "host": settings.MANAGED_DB_HOST,
            "port": int(settings.MANAGED_DB_PORT or 5432),
            "database_name": settings.MANAGED_DB_NAME,
            "username": settings.MANAGED_DB_USER,
            "default_schema": settings.MANAGED_SCHEMA,
        },
    )
    return source


def _apply_filter(frame, spec):
    column = spec.get("column")
    op = spec.get("op", "eq")
    value = spec.get("value")
    if column not in frame.columns:
        raise ValueError(f"Filter column not found: {column}")
    series = frame[column]
    if op == "eq":
        return frame[series == value]
    if op == "ne":
        return frame[series != value]
    if op == "gt":
        return frame[series > value]
    if op == "gte":
        return frame[series >= value]
    if op == "lt":
        return frame[series < value]
    if op == "lte":
        return frame[series <= value]
    if op == "contains":
        return frame[series.astype(str).str.contains(str(value), case=False, na=False)]
    if op == "in":
        values = value if isinstance(value, list) else [value]
        return frame[series.isin(values)]
    if op == "isnull":
        return frame[series.isna()]
    if op == "notnull":
        return frame[series.notna()]
    raise ValueError(f"Unsupported filter operator: {op}")


def apply_transformations(frame, steps):
    for step in steps or []:
        if not isinstance(step, dict):
            raise ValueError("Each transformation step must be an object.")
        kind = step.get("type")
        if kind == "select_columns":
            columns = step.get("columns") or []
            missing = [c for c in columns if c not in frame.columns]
            if missing:
                raise ValueError(f"Missing columns for select: {missing}")
            frame = frame[columns]
        elif kind == "drop_columns":
            frame = frame.drop(columns=[c for c in step.get("columns", []) if c in frame.columns])
        elif kind == "rename":
            frame = frame.rename(columns=step.get("mapping", {}))
        elif kind == "filter":
            frame = _apply_filter(frame, step)
        elif kind == "derive":
            name = step.get("name")
            expression = step.get("expression")
            if not name or not expression:
                raise ValueError("Derive step requires name and expression.")
            frame[name] = frame.eval(expression)
        elif kind == "fillna":
            frame = frame.fillna(step.get("value"))
        else:
            raise ValueError(f"Unsupported transformation type: {kind}")
    return frame


def _write_chunk(frame, table, schema, first):
    engine = ManagedConnector().engine()
    frame.to_sql(
        table,
        engine,
        schema=schema,
        if_exists="replace" if first else "append",
        index=False,
        method="multi",
        chunksize=1000,
    )


def _register_output_dataset(pipeline, output_table):
    source = get_managed_source(pipeline.organization)
    connector = ManagedConnector()
    columns = connector.get_columns(output_table, settings.MANAGED_SCHEMA)
    dataset, _ = Dataset.objects.update_or_create(
        data_source=source,
        schema_name=settings.MANAGED_SCHEMA,
        table_name=output_table,
        defaults={
            "organization": pipeline.organization,
            "name": f"{settings.MANAGED_SCHEMA}.{output_table}",
            "row_count": connector.get_row_count(output_table, settings.MANAGED_SCHEMA),
            "column_count": len(columns),
            "owner": pipeline.created_by,
            "last_discovered_at": timezone.now(),
        },
    )
    names = []
    for column in columns:
        names.append(column["name"])
        DatasetColumn.objects.update_or_create(
            dataset=dataset,
            name=column["name"],
            defaults={
                "data_type": column.get("data_type", "")[:120],
                "ordinal_position": column.get("ordinal_position", 0),
                "nullable": bool(column.get("nullable", True)),
                "is_primary_key": bool(column.get("is_primary_key", False)),
            },
        )
    dataset.columns.exclude(name__in=names).delete()
    latest = dataset.versions.first()
    checksum = f"pipeline:{pipeline.pk}:{latest.version if latest else 1}"
    SchemaVersion.objects.create(
        dataset=dataset,
        version=(latest.version + 1) if latest else 1,
        columns_snapshot=columns,
        checksum=checksum,
    )
    return dataset


def execute_pipeline(execution, user=None):
    pipeline = execution.pipeline
    dataset = pipeline.source_dataset
    started = time.perf_counter()
    execution.status = PipelineExecution.STATUS_RUNNING
    execution.started_at = timezone.now()
    execution.save(update_fields=["status", "started_at"])
    log(execution, f"Pipeline '{pipeline.name}' started for dataset {dataset.name}.")

    try:
        output_table = safe_identifier(pipeline.output_table)
        ManagedConnector().ensure_schema()
        connector = get_connector(dataset.data_source)
        table = dataset.table_name or dataset.name
        rows_read = rows_written = 0
        first = True

        for chunk in connector.iter_data(table, dataset.schema_name):
            rows_read += len(chunk)
            transformed = apply_transformations(chunk, pipeline.transformations)
            if transformed is None or not len(transformed.columns):
                continue
            _write_chunk(transformed, output_table, settings.MANAGED_SCHEMA, first)
            first = False
            rows_written += len(transformed)

        if first:
            log(execution, "No rows produced; creating empty output table.", ExecutionLog.LEVEL_WARNING)
            empty = pd.DataFrame(columns=[c.name for c in dataset.columns.all()])
            _write_chunk(empty, output_table, settings.MANAGED_SCHEMA, True)

        output_dataset = _register_output_dataset(pipeline, output_table)
        from services.lineage import add_dataset_edge, ensure_dataset_node

        source_node = ensure_dataset_node(dataset)
        target_node = ensure_dataset_node(output_dataset)
        add_dataset_edge(
            source_node,
            target_node,
            edge_type="TRANSFORMATION",
            metadata={
                "pipeline_id": pipeline.pk,
                "pipeline_name": pipeline.name,
                "execution_id": execution.pk,
                "transformations": pipeline.transformations,
            },
            user=user,
        )

        execution.status = PipelineExecution.STATUS_SUCCESS
        execution.rows_read = rows_read
        execution.rows_written = rows_written
        execution.finished_at = timezone.now()
        execution.duration_ms = int((time.perf_counter() - started) * 1000)
        execution.save()
        pipeline.last_run_at = timezone.now()
        pipeline.save(update_fields=["last_run_at"])
        log(execution, f"Completed: {rows_read} rows read, {rows_written} rows written to {output_table}.")
        return execution
    except Exception as exc:
        execution.status = PipelineExecution.STATUS_FAILED
        execution.error_message = str(exc)[:3000]
        execution.finished_at = timezone.now()
        execution.duration_ms = int((time.perf_counter() - started) * 1000)
        execution.save()
        log(execution, f"Pipeline failed: {exc}", ExecutionLog.LEVEL_ERROR)
        raise
