import math
import time
from collections import Counter

import numpy as np
import pandas as pd
from django.conf import settings
from django.utils import timezone

from apps.catalog.models import DatasetColumn
from services.connectors import get_connector
from .models import ColumnProfile, DataProfile

EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
PHONE_RE = r"^\+?[0-9][0-9\-\s().]{6,}$"
UUID_RE = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
BOOL_VALUES = {"true", "false", "yes", "no", "t", "f", "0", "1", "y", "n"}


def _new_state():
    return {
        "count": 0,
        "nonnull": 0,
        "nulls": 0,
        "distinct": set(),
        "distinct_capped": False,
        "top": Counter(),
        "numeric_valid": 0,
        "date_valid": 0,
        "bool_valid": 0,
        "num_count": 0,
        "num_sum": 0.0,
        "num_sumsq": 0.0,
        "num_min": None,
        "num_max": None,
        "num_sample": [],
        "len_count": 0,
        "len_sum": 0,
        "len_min": None,
        "len_max": None,
        "email_match": 0,
        "phone_match": 0,
        "uuid_match": 0,
        "object_dtype": False,
    }


def _merge_top(state, values):
    if not len(values):
        return
    counts = values.astype(str).value_counts().head(100)
    state["top"].update({str(k): int(v) for k, v in counts.items()})
    if len(state["top"]) > 5000:
        state["top"] = Counter(dict(state["top"].most_common(2000)))


def _process_chunk(chunk, state, row_hashes, counters, freshness_column=None):
    chunk.columns = [str(c) for c in chunk.columns]
    counters["row_total"] += len(chunk)
    if counters["sample_columns"] is None:
        counters["sample_columns"] = list(chunk.columns)

    if freshness_column and freshness_column in chunk.columns:
        parsed = pd.to_datetime(chunk[freshness_column], errors="coerce", utc=True)
        latest = parsed.max()
        if pd.notna(latest):
            current = counters["freshness_max"]
            counters["freshness_max"] = latest if current is None else max(current, latest)

    if len(counters["sample_rows"]) < 5:
        head = chunk.head(5 - len(counters["sample_rows"]))
        counters["sample_rows"].extend(_json_safe(head.to_dict(orient="records")))

    for column in chunk.columns:
        series = chunk[column]
        st = state.setdefault(column, _new_state())
        st["count"] += len(series)
        nulls = int(series.isna().sum())
        st["nulls"] += nulls
        nonnull = series.dropna()
        n = len(nonnull)
        if not n:
            continue
        st["nonnull"] += n
        if not st["distinct_capped"]:
            st["distinct"].update(nonnull.unique().tolist())
            if len(st["distinct"]) > settings.MAX_DISTINCT_TRACKING:
                st["distinct_capped"] = True
                st["distinct"] = None
        _merge_top(st, nonnull)

        is_object = series.dtype == object
        st["object_dtype"] = st["object_dtype"] or is_object
        numeric = pd.to_numeric(nonnull, errors="coerce")
        numeric_valid = int(numeric.notna().sum())
        st["numeric_valid"] += numeric_valid
        if numeric_valid:
            vals = numeric.dropna().astype(float)
            st["num_count"] += len(vals)
            st["num_sum"] += float(vals.sum())
            st["num_sumsq"] += float((vals ** 2).sum())
            chunk_min, chunk_max = float(vals.min()), float(vals.max())
            st["num_min"] = chunk_min if st["num_min"] is None else min(st["num_min"], chunk_min)
            st["num_max"] = chunk_max if st["num_max"] is None else max(st["num_max"], chunk_max)
            if len(st["num_sample"]) < 20000:
                st["num_sample"].extend(vals.head(2000).tolist())

        if is_object:
            lowered = nonnull.astype(str).str.lower()
            st["bool_valid"] += int(lowered.isin(BOOL_VALUES).sum())
            if numeric_valid / n < 0.5:
                sample = nonnull.head(200)
                parsed = pd.to_datetime(sample, errors="coerce", utc=True, format="mixed")
                ratio = parsed.notna().mean()
                if ratio >= 0.6:
                    st["date_valid"] += int(ratio * n)
            lengths = nonnull.astype(str).str.len()
            st["len_count"] += n
            st["len_sum"] += int(lengths.sum())
            lmin, lmax = int(lengths.min()), int(lengths.max())
            st["len_min"] = lmin if st["len_min"] is None else min(st["len_min"], lmin)
            st["len_max"] = lmax if st["len_max"] is None else max(st["len_max"], lmax)
            st["email_match"] += int(nonnull.astype(str).str.match(EMAIL_RE).sum())
            st["phone_match"] += int(nonnull.astype(str).str.match(PHONE_RE).sum())
            st["uuid_match"] += int(nonnull.astype(str).str.match(UUID_RE).sum())

    if not counters["hash_capped"]:
        try:
            hashes = pd.util.hash_pandas_object(chunk, index=False).tolist()
            for h in hashes:
                if h in row_hashes:
                    counters["duplicate_rows"] += 1
                else:
                    row_hashes.add(h)
                    if len(row_hashes) > 2_000_000:
                        counters["hash_capped"] = True
                        break
        except Exception:
            counters["hash_capped"] = True


def _json_safe(value):
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        v = float(value)
        return None if math.isnan(v) or math.isinf(v) else v
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def _freshness(last_data_at, threshold_hours, now):
    if not last_data_at:
        return 0.0, None, "UNKNOWN"
    hours = max((now - last_data_at).total_seconds() / 3600, 0.0)
    threshold = max(int(threshold_hours or 24), 1)
    if hours <= threshold:
        return 100.0, hours, "FRESH"
    over = (hours - threshold) / (threshold * 4)
    return max(0.0, 100.0 * (1 - over)), hours, "STALE"


def _detect_pattern(st):
    nonnull = st["nonnull"]
    if not nonnull:
        return "", False
    ratios = {
        "email": st["email_match"] / nonnull,
        "phone": st["phone_match"] / nonnull,
        "uuid": st["uuid_match"] / nonnull,
    }
    pattern, ratio = max(ratios.items(), key=lambda item: item[1])
    if ratio >= 0.8:
        return pattern, True
    return "", False


def _infer_type(st):
    nonnull = st["nonnull"]
    if not nonnull:
        return "empty", 1.0
    numeric_ratio = st["numeric_valid"] / nonnull
    date_ratio = st["date_valid"] / nonnull
    bool_ratio = st["bool_valid"] / nonnull
    if numeric_ratio >= 0.9:
        return "numeric", numeric_ratio
    if bool_ratio >= 0.9:
        return "boolean", bool_ratio
    if date_ratio >= 0.7:
        return "datetime", date_ratio
    return "text", 1.0


def _column_profile(profile, name, st, dataset_column):
    detected_type, validity = _infer_type(st)
    pattern, is_pii_pattern = _detect_pattern(st)
    is_pii = is_pii_pattern or bool(dataset_column and dataset_column.is_pii)
    null_pct = (st["nulls"] / st["count"]) if st["count"] else 0.0

    distinct_count = None
    uniqueness_ratio = None
    if not st["distinct_capped"]:
        distinct_count = len(st["distinct"]) if st["distinct"] is not None else None
        if st["nonnull"]:
            uniqueness_ratio = distinct_count / st["nonnull"] if distinct_count is not None else None

    mean = median = stddev = None
    histogram = []
    min_value = max_value = ""
    if detected_type == "numeric" and st["num_count"]:
        mean = st["num_sum"] / st["num_count"]
        variance = max(st["num_sumsq"] / st["num_count"] - mean ** 2, 0)
        stddev = math.sqrt(variance)
        if st["num_sample"]:
            arr = np.array(st["num_sample"], dtype=float)
            median = float(np.median(arr))
            hist, edges = np.histogram(arr, bins=min(10, max(2, len(arr))))
            histogram = [
                {"bin": f"{edges[i]:.4g}..{edges[i + 1]:.4g}", "count": int(hist[i])}
                for i in range(len(hist))
            ]
        min_value = f"{st['num_min']:.6g}"
        max_value = f"{st['num_max']:.6g}"
    elif st["object_dtype"] and st["nonnull"]:
        top = st["top"]
        if top:
            min_value = min(top.keys())[:255]
            max_value = max(top.keys())[:255]

    top_values = [{"value": k, "count": v} for k, v in st["top"].most_common(20)]

    column_profile = ColumnProfile.objects.create(
        profile=profile,
        column_name=name,
        detected_type=detected_type,
        null_count=st["nulls"],
        null_percentage=round(null_pct * 100, 4),
        distinct_count=distinct_count,
        approx_distinct=st["distinct_capped"],
        uniqueness_ratio=uniqueness_ratio,
        min_value=min_value,
        max_value=max_value,
        mean_value=mean,
        median_value=median,
        stddev_value=stddev,
        min_length=st["len_min"],
        max_length=st["len_max"],
        avg_length=(st["len_sum"] / st["len_count"]) if st["len_count"] else None,
        top_values=_json_safe(top_values),
        histogram=_json_safe(histogram),
        is_pii=is_pii,
        pattern=pattern,
    )

    if is_pii and dataset_column and not dataset_column.is_pii:
        dataset_column.is_pii = True
        dataset_column.sensitivity = "CONFIDENTIAL"
        dataset_column.save(update_fields=["is_pii", "sensitivity"])

    return {
        "validity": validity,
        "null_pct": null_pct,
        "distinct_capped": st["distinct_capped"],
    }


def profile_dataset(profile, user=None):
    started = time.perf_counter()
    dataset = profile.dataset
    connector = get_connector(dataset.data_source)
    table = dataset.table_name or dataset.name
    schema = dataset.schema_name

    state = {}
    row_hashes = set()
    counters = {
        "row_total": 0,
        "duplicate_rows": 0,
        "sample_rows": [],
        "sample_columns": None,
        "hash_capped": False,
        "freshness_max": None,
    }

    try:
        for chunk in connector.iter_data(table, schema):
            _process_chunk(chunk, state, row_hashes, counters, dataset.freshness_column)

        column_meta = {c.name: c for c in dataset.columns.all()}
        column_count = len(state)
        total_cells = sum(st["count"] for st in state.values())
        null_cells = sum(st["nulls"] for st in state.values())
        completeness = (1 - null_cells / total_cells) if total_cells else 0.0
        uniqueness = (1 - counters["duplicate_rows"] / counters["row_total"]) if counters["row_total"] else 0.0

        validity_scores = []
        high_null_columns = 0
        for name, st in state.items():
            result = _column_profile(profile, name, st, column_meta.get(name))
            validity_scores.append(result["validity"])
            if result["null_pct"] > 0.5:
                high_null_columns += 1

        validity = float(np.mean(validity_scores)) if validity_scores else 0.0
        consistency = (1 - high_null_columns / column_count) if column_count else 0.0
        now = timezone.now()
        freshness, freshness_hours, freshness_status = _freshness(
            counters["freshness_max"], dataset.freshness_threshold_hours, now
        )
        if dataset.freshness_column:
            quality_score = (
                completeness * 0.35 + uniqueness * 0.15 + validity * 0.25
                + consistency * 0.10 + (freshness / 100) * 0.15
            )
        else:
            quality_score = (
                completeness * 0.4 + uniqueness * 0.2 + validity * 0.3 + consistency * 0.1
            )

        profile.status = DataProfile.STATUS_SUCCESS
        profile.row_count = counters["row_total"]
        profile.column_count = column_count
        profile.total_cells = total_cells
        profile.null_cells = null_cells
        profile.duplicate_rows = counters["duplicate_rows"]
        profile.completeness = round(completeness * 100, 2)
        profile.uniqueness = round(uniqueness * 100, 2)
        profile.validity = round(validity * 100, 2)
        profile.consistency = round(consistency * 100, 2)
        profile.freshness = round(freshness, 2)
        profile.freshness_hours = round(freshness_hours, 2) if freshness_hours is not None else None
        profile.quality_score = round(quality_score * 100, 2)
        profile.duration_ms = int((time.perf_counter() - started) * 1000)
        profile.profiled_at = now
        profile.save()

        dataset.row_count = counters["row_total"]
        dataset.column_count = column_count
        dataset.last_data_at = counters["freshness_max"]
        dataset.freshness_status = freshness_status
        dataset.freshness_checked_at = now
        dataset.save(update_fields=[
            "row_count", "column_count", "last_data_at", "freshness_status", "freshness_checked_at",
        ])
        return profile
    except Exception as exc:
        profile.status = DataProfile.STATUS_FAILED
        profile.error_message = str(exc)[:2000]
        profile.duration_ms = int((time.perf_counter() - started) * 1000)
        profile.profiled_at = timezone.now()
        profile.save()
        raise
