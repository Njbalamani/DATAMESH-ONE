import logging
from datetime import timedelta

import pandas as pd
from django.utils import timezone
from sqlalchemy import text

from services.connectors import get_connector
from services.connectors.base import quote_identifier

logger = logging.getLogger(__name__)


def enforce_retention(policy, dry_run=True):
    dataset = policy.dataset
    if not policy.date_column:
        raise ValueError("Retention policy requires a date_column.")
    if dataset.data_source.source_type not in ("POSTGRES", "MYSQL", "MANAGED"):
        raise ValueError("Retention enforcement only supports database-backed datasets.")

    connector = get_connector(dataset.data_source)
    dialect = "mysql" if dataset.data_source.source_type == "MYSQL" else "ansi"
    table = quote_identifier(dataset.table_name or dataset.name, dialect)
    schema = quote_identifier(dataset.schema_name, dialect) if dataset.schema_name else None
    target = f"{schema}.{table}" if schema else table
    column = quote_identifier(policy.date_column, dialect)
    cutoff = timezone.now() - timedelta(days=policy.retention_days)

    engine = connector.engine()
    connection = engine.connect()
    try:
        if policy.action == "ARCHIVE":
            archive_table = f"{dataset.table_name or dataset.name}_archive"
            select_sql = text(f"SELECT * FROM {target} WHERE {column} < :cutoff")
            frame = pd.read_sql(select_sql, connection, params={"cutoff": cutoff})
            if len(frame):
                from services.connectors import ManagedConnector

                frame.to_sql(
                    archive_table,
                    ManagedConnector().engine(),
                    schema=None,
                    if_exists="append",
                    index=False,
                    chunksize=1000,
                    method="multi",
                )
            delete_sql = text(f"DELETE FROM {target} WHERE {column} < :cutoff")
            result = connection.execute(delete_sql, {"cutoff": cutoff})
        elif policy.action == "DELETE":
            delete_sql = text(f"DELETE FROM {target} WHERE {column} < :cutoff")
            result = connection.execute(delete_sql, {"cutoff": cutoff})
        else:
            raise ValueError(f"Retention action '{policy.action}' is not supported for automated enforcement.")

        affected = max(result.rowcount or 0, 0)
        if dry_run:
            connection.rollback()
        else:
            connection.commit()
            policy.last_enforced_at = timezone.now()
            policy.last_enforced_rows = affected
            policy.save(update_fields=["last_enforced_at", "last_enforced_rows"])
        return {"affected_rows": affected, "dry_run": dry_run, "cutoff": cutoff}
    finally:
        connection.close()
