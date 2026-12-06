import re
import time

import numpy as np
import pandas as pd
from django.conf import settings
from django.utils import timezone

from apps.catalog.models import Dataset
from services.connectors import get_connector
from .models import QualityResult, QualityRun, QualityRule

MAX_UNIQUE_TRACKING = 1_000_000
MAX_ROW_HASH_TRACKING = 2_000_000
FORBIDDEN_SQL = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|merge|call|execute|do|vacuum|analyze|reindex|cluster|set|reset)\b",
    re.IGNORECASE,
)


def validate_custom_sql(query):
    cleaned = re.sub(r"--[^\n]*", " ", query or "")
    cleaned = re.sub(r"/\*.*?\*/", " ", cleaned, flags=re.DOTALL).strip()
    if not re.match(r"^(select|with)\b", cleaned, re.IGNORECASE):
        raise ValueError("Custom SQL rules must use a SELECT or WITH statement.")
    if ";" in cleaned:
        raise ValueError("Custom SQL rules must contain a single statement without semicolons.")
    if FORBIDDEN_SQL.search(cleaned):
        raise ValueError("Custom SQL rules may only contain read-only SELECT queries.")
    return query.strip()


def _samples(series, mask, limit=10):
    if mask is None:
        return []
    try:
        values = series[mask].head(limit).tolist()
    except Exception:
        return []
    return [str(v)[:200] for v in values]


def _referenced_values(rule, dataset):
    config = rule.config or {}
    target_id = config.get("references_dataset")
    target_column = config.get("references_column")
    if not target_id or not target_column:
        raise ValueError("Referential integrity rules require references_dataset and references_column.")
    referenced = Dataset.objects.filter(pk=target_id).first()
    if not referenced:
        raise ValueError("Referenced dataset was not found.")
    if referenced.organization_id != dataset.organization_id:
        raise ValueError("Referenced dataset belongs to another organization.")
    if not referenced.columns.filter(name=target_column).exists():
        raise ValueError(f"Referenced column '{target_column}' does not exist.")
    connector = get_connector(referenced.data_source)
    values = set()
    for chunk in connector.iter_data(referenced.table_name or referenced.name, referenced.schema_name, columns=[target_column]):
        for value in chunk[target_column].dropna().unique().tolist():
            values.add(str(value))
            if len(values) > MAX_UNIQUE_TRACKING:
                raise ValueError("Referenced dataset has too many distinct values for an exact referential check.")
    return values


def _evaluate_chunks(rule, connector, dataset):
    column = rule.column_name
    total = 0
    failing = 0
    samples = []
    metric = None
    seen = set()
    seen_capped = False
    row_hashes = set()
    ref_values = None
    duplicate_columns = (rule.config or {}).get("columns") or None
    config = rule.config or {}
    table = dataset.table_name or dataset.name
    schema = dataset.schema_name

    for chunk in connector.iter_data(table, schema):
        chunk.columns = [str(c) for c in chunk.columns]
        total += len(chunk)
        if column and column not in chunk.columns:
            raise ValueError(f"Column '{column}' not found in dataset.")

        series = chunk[column] if column else None
        rule_type = rule.rule_type

        if rule_type == QualityRule.NOT_NULL:
            mask = series.isna()
            failing += int(mask.sum())
            if len(samples) < 10:
                samples.extend(_samples(series, mask, 10 - len(samples)))

        elif rule_type == QualityRule.UNIQUE:
            if not seen_capped:
                for value in series.dropna().unique():
                    key = repr(value)
                    if key in seen:
                        failing += 1
                    else:
                        seen.add(key)
                        if len(seen) > MAX_UNIQUE_TRACKING:
                            seen_capped = True
                            break

        elif rule_type == QualityRule.RANGE:
            numeric = pd.to_numeric(series, errors="coerce")
            low = config.get("min")
            high = config.get("max")
            if low is None and high is None:
                raise ValueError("Range rule requires config.min and/or config.max.")
            mask = pd.Series(False, index=series.index)
            if low is not None:
                mask |= numeric < float(low)
            if high is not None:
                mask |= numeric > float(high)
            mask &= numeric.notna()
            failing += int(mask.sum())
            if len(samples) < 10:
                samples.extend(_samples(series, mask, 10 - len(samples)))

        elif rule_type == QualityRule.REGEX:
            pattern = config.get("pattern", "")
            if not pattern:
                raise ValueError("Regex rule requires config.pattern.")
            mask = ~series.astype(str).str.match(pattern, na=False) & series.notna()
            failing += int(mask.sum())
            if len(samples) < 10:
                samples.extend(_samples(series, mask, 10 - len(samples)))

        elif rule_type == QualityRule.ALLOWED_VALUES:
            allowed = {str(v) for v in config.get("values", [])}
            if not allowed:
                raise ValueError("Allowed values rule requires config.values.")
            mask = ~series.astype(str).isin(allowed) & series.notna()
            failing += int(mask.sum())
            if len(samples) < 10:
                samples.extend(_samples(series, mask, 10 - len(samples)))

        elif rule_type == QualityRule.TYPE_CHECK:
            expected = config.get("expected_type", "numeric")
            nonnull = series.dropna()
            if expected == "numeric":
                converted = pd.to_numeric(nonnull, errors="coerce")
            elif expected == "datetime":
                converted = pd.to_datetime(nonnull, errors="coerce", utc=True)
            else:
                raise ValueError(f"Unsupported expected_type: {expected}")
            mask = converted.isna()
            failing += int(mask.sum())
            if len(samples) < 10:
                samples.extend(_samples(nonnull, mask, 10 - len(samples)))

        elif rule_type == QualityRule.REFERENTIAL_INTEGRITY:
            if ref_values is None:
                ref_values = _referenced_values(rule, dataset)
            values = series
            mask_series = series.notna()
            if mask_series.any():
                invalid = ~values[mask_series].astype(str).isin(ref_values)
                mask = pd.Series(False, index=series.index)
                mask.loc[invalid.index] = invalid
                failing += int(mask.sum())
                if len(samples) < 10:
                    samples.extend(_samples(series, mask, 10 - len(samples)))
            if config.get("allow_null") is False:
                null_mask = series.isna()
                failing += int(null_mask.sum())
                if len(samples) < 10:
                    samples.extend(_samples(series, null_mask, 10 - len(samples)))

        elif rule_type == QualityRule.DUPLICATE_ROWS:
            if len(row_hashes) > MAX_ROW_HASH_TRACKING:
                raise ValueError("Dataset is too large for exact duplicate-row detection; limit columns in the rule config.")
            subset = duplicate_columns
            if subset:
                missing = [c for c in subset if c not in chunk.columns]
                if missing:
                    raise ValueError(f"Duplicate columns not found: {missing}")
            hashes = pd.util.hash_pandas_object(chunk[subset] if subset else chunk, index=False).tolist()
            for value in hashes:
                if value in row_hashes:
                    failing += 1
                else:
                    row_hashes.add(value)

        else:
            raise ValueError(f"Unsupported rule type for streaming evaluation: {rule.rule_type}")

    return total, failing, samples, metric, seen_capped


def evaluate_rule(rule, user=None):
    started = time.perf_counter()
    dataset = rule.dataset
    run = QualityRun.objects.create(
        rule=rule,
        dataset=dataset,
        threshold=rule.threshold,
        executed_by=user,
        status=QualityRun.STATUS_RUNNING,
    )
    try:
        connector = get_connector(dataset.data_source)
        table = dataset.table_name or dataset.name
        schema = dataset.schema_name
        metric = None
        details = {}
        samples = []
        capped = False

        if rule.rule_type == QualityRule.ROW_COUNT:
            total = connector.get_row_count(table, schema)
            low = (rule.config or {}).get("min", 0)
            high = (rule.config or {}).get("max")
            failing = 0 if total >= int(low) and (high is None or total <= int(high)) else 1
            metric = float(total)
        elif rule.rule_type == QualityRule.CUSTOM_SQL:
            if dataset.data_source.source_type not in ("POSTGRES", "MYSQL", "MANAGED"):
                raise ValueError("Custom SQL is only supported for database data sources.")
            from sqlalchemy import text

            query = validate_custom_sql((rule.config or {}).get("sql", ""))
            with connector.engine().begin() as connection:
                if dataset.data_source.source_type in ("POSTGRES", "MANAGED"):
                    connection.execute(text("SET TRANSACTION READ ONLY"))
                elif dataset.data_source.source_type == "MYSQL":
                    connection.execute(text("SET SESSION TRANSACTION READ ONLY"))
                result = connection.execute(text(query)).scalar()
            metric = float(result) if result is not None else None
            expected = (rule.config or {}).get("expected")
            failing = 0 if float(result or 0) == float(expected or 0) else 1
            details["query"] = query
        else:
            total, failing, samples, metric, capped = _evaluate_chunks(rule, connector, dataset)

        total = int(total)
        failing = int(failing)
        score = 100.0 if total == 0 else max(0.0, (1 - failing / total) * 100)

        if score >= rule.threshold:
            status = QualityRun.STATUS_PASSED
        elif score >= max(rule.threshold - 10, 0):
            status = QualityRun.STATUS_WARNING
        else:
            status = QualityRun.STATUS_FAILED

        run.status = status
        run.score = round(score, 2)
        run.total_rows = total
        run.failing_rows = failing
        run.metric_value = metric
        run.details = {"capped_uniqueness_tracking": capped, **details}
        run.finished_at = timezone.now()
        run.duration_ms = int((time.perf_counter() - started) * 1000)
        run.message = f"{failing} of {total} rows failed"
        run.save()
        QualityResult.objects.create(
            run=run,
            column_name=rule.column_name,
            failing_rows=failing,
            failing_percentage=round((failing / total * 100) if total else 0, 4),
            sample_failures=samples,
            details={"rule_type": rule.rule_type},
        )
        return run
    except Exception as exc:
        run.status = QualityRun.STATUS_ERROR
        run.message = str(exc)[:2000]
        run.finished_at = timezone.now()
        run.duration_ms = int((time.perf_counter() - started) * 1000)
        run.save()
        raise


def run_dataset_rules(dataset, user=None):
    runs = []
    for rule in dataset.quality_rules.filter(is_active=True):
        try:
            runs.append(evaluate_rule(rule, user=user))
        except Exception:
            continue
    return runs
