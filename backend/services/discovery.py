import hashlib
import json
import logging

from django.conf import settings
from django.utils import timezone

from apps.catalog.models import Dataset, DatasetColumn, SchemaVersion
from services.connectors import get_connector

logger = logging.getLogger(__name__)

SYSTEM_SCHEMAS = {"pg_catalog", "information_schema", "pg_toast", "mysql", "performance_schema", "sys"}
PII_PATTERNS = (
    "email", "phone", "mobile", "ssn", "social_security", "passport", "dob", "birth",
    "address", "street", "zip", "postal", "salary", "card", "iban", "account_number",
)


def _detect_pii(column_name):
    lowered = column_name.lower()
    return any(pattern in lowered for pattern in PII_PATTERNS)


def _snapshot(columns):
    return [
        {
            "name": c["name"],
            "data_type": c.get("data_type", ""),
            "nullable": bool(c.get("nullable", True)),
            "is_primary_key": bool(c.get("is_primary_key", False)),
            "is_foreign_key": bool(c.get("is_foreign_key", False)),
        }
        for c in columns
    ]


def discover_source(data_source, user=None):
    connector = get_connector(data_source)
    if data_source.source_type == "MANAGED" and hasattr(connector, "ensure_schema"):
        connector.ensure_schema()
    organization = data_source.organization
    created = 0
    updated = 0
    errors = []

    scoped_schema = getattr(data_source.connection, "default_schema", "") or ""
    if data_source.source_type in ("POSTGRES", "MYSQL", "MANAGED") and not scoped_schema and data_source.source_type == "MANAGED":
        scoped_schema = settings.MANAGED_SCHEMA
    try:
        tables = connector.list_tables(scoped_schema or None)
    except Exception as exc:  # pragma: no cover - defensive
        logger.exception("Schema discovery failed for source %s", data_source.pk)
        raise RuntimeError(f"Unable to list tables: {exc}") from exc

    for table in tables:
        schema_name = table.get("schema") or ""
        table_name = table.get("name")
        if not table_name or schema_name in SYSTEM_SCHEMAS:
            continue
        if data_source.source_type == "MANAGED" and schema_name != settings.MANAGED_SCHEMA:
            continue
        try:
            columns = connector.get_columns(table_name, schema_name)
            foreign_keys = connector.get_foreign_keys(table_name, schema_name)
            fk_columns = {fk["column"] for fk in foreign_keys}
            for column in columns:
                column["is_foreign_key"] = column["name"] in fk_columns
            row_count = connector.get_row_count(table_name, schema_name)
        except Exception as exc:
            logger.warning("Failed to inspect %s.%s: %s", schema_name, table_name, exc)
            errors.append({"schema": schema_name, "table": table_name, "error": str(exc)})
            continue

        display_name = f"{schema_name}.{table_name}" if schema_name else table_name
        dataset, was_created = Dataset.objects.update_or_create(
            data_source=data_source,
            schema_name=schema_name,
            table_name=table_name,
            defaults={
                "organization": organization,
                "name": display_name[:255],
                "row_count": row_count or 0,
                "column_count": len(columns),
                "is_active": True,
                "last_discovered_at": timezone.now(),
                "owner": data_source.owner,
            },
        )
        if was_created:
            created += 1
        else:
            updated += 1

        snapshot = _snapshot(columns)
        checksum = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode("utf-8")).hexdigest()
        latest = dataset.versions.first()
        if not latest or latest.checksum != checksum:
            version = SchemaVersion.objects.create(
                dataset=dataset,
                version=(latest.version + 1) if latest else 1,
                columns_snapshot=snapshot,
                checksum=checksum,
                created_by=user,
            )
            if latest:
                before_map = {c["name"]: c for c in latest.columns_snapshot}
                after_map = {c["name"]: c for c in snapshot}
                common = set(before_map) & set(after_map)
                changes = {
                    "added": sorted(set(after_map) - set(before_map)),
                    "removed": sorted(set(before_map) - set(after_map)),
                    "type_changed": sorted(
                        name for name in common
                        if before_map[name].get("data_type") != after_map[name].get("data_type")
                    ),
                    "previous_version": latest.version,
                    "version": version.version,
                }
                if changes["added"] or changes["removed"] or changes["type_changed"]:
                    from apps.alerts.models import Alert
                    from apps.alerts.services import create_alert

                    create_alert(
                        organization,
                        f"Schema changed: {dataset.name}",
                        (
                            f"Schema version {version.version} added {changes['added']}, "
                            f"removed {changes['removed']} and changed types for {changes['type_changed']}."
                        ),
                        Alert.SCHEMA_CHANGE,
                        Alert.MEDIUM,
                        dedup_key=f"schema:{dataset.id}:{version.version}",
                        dataset=dataset,
                    )

        names = [c["name"] for c in columns]
        for column in columns:
            is_pii = _detect_pii(column["name"])
            DatasetColumn.objects.update_or_create(
                dataset=dataset,
                name=column["name"],
                defaults={
                    "data_type": column.get("data_type", "")[:120],
                    "ordinal_position": column.get("ordinal_position", 0),
                    "nullable": bool(column.get("nullable", True)),
                    "is_primary_key": bool(column.get("is_primary_key", False)),
                    "is_foreign_key": bool(column.get("is_foreign_key", False)),
                    "is_pii": is_pii,
                    "sensitivity": "CONFIDENTIAL" if is_pii else "INTERNAL",
                },
            )
        dataset.columns.exclude(name__in=names).delete()

    return {
        "created": created,
        "updated": updated,
        "total": created + updated,
        "errors": errors,
    }
