import time
from urllib.parse import quote_plus

import pandas as pd
from django.conf import settings
from sqlalchemy import create_engine, text

from .base import quote_identifier


class PostgresConnector:
    dialect = "postgres"

    def __init__(self, data_source):
        self.data_source = data_source
        self.connection = data_source.connection
        self.timeout = settings.QUERY_TIMEOUT_SECONDS

    def engine(self):
        conn = self.connection
        password = quote_plus(conn.get_password())
        url = (
            f"postgresql+psycopg2://{quote_plus(conn.username)}:{password}"
            f"@{conn.host}:{conn.port or 5432}/{conn.database_name}"
        )
        return create_engine(
            url,
            connect_args={"options": f"-c statement_timeout={int(self.timeout * 1000)}", "connect_timeout": 10},
            pool_pre_ping=True,
        )

    def test(self):
        started = time.perf_counter()
        with self.engine().connect() as c:
            c.execute(text("SELECT 1"))
        return True, "Connection successful", round((time.perf_counter() - started) * 1000)

    def list_schemas(self):
        sql = """SELECT schema_name FROM information_schema.schemata
                 WHERE schema_name NOT IN ('pg_catalog','information_schema','pg_toast')
                 ORDER BY schema_name"""
        with self.engine().connect() as c:
            return [r[0] for r in c.execute(text(sql))]

    def list_tables(self, schema=None):
        sql = """SELECT table_schema, table_name, table_type FROM information_schema.tables
                 WHERE table_schema NOT IN ('pg_catalog','information_schema','pg_toast')"""
        params = {}
        if schema:
            sql += " AND table_schema = :schema"
            params["schema"] = schema
        sql += " ORDER BY table_schema, table_name"
        with self.engine().connect() as c:
            return [
                {"schema": r[0], "name": r[1], "type": r[2]}
                for r in c.execute(text(sql), params)
            ]

    def get_columns(self, table, schema=None):
        sql = """SELECT c.column_name, c.data_type, c.is_nullable, c.ordinal_position,
                        CASE WHEN k.column_name IS NOT NULL THEN true ELSE false END AS is_primary_key
                 FROM information_schema.columns c
                 LEFT JOIN (
                   SELECT kcu.table_schema, kcu.table_name, kcu.column_name
                   FROM information_schema.table_constraints tc
                   JOIN information_schema.key_column_usage kcu
                     ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
                   WHERE tc.constraint_type = 'PRIMARY KEY'
                 ) k ON k.table_schema = c.table_schema AND k.table_name = c.table_name AND k.column_name = c.column_name
                 WHERE c.table_name = :table"""
        params = {"table": table}
        if schema:
            sql += " AND c.table_schema = :schema"
            params["schema"] = schema
        sql += " ORDER BY c.ordinal_position"
        with self.engine().connect() as c:
            return [
                {
                    "name": r[0], "data_type": r[1], "nullable": r[2] == "YES",
                    "ordinal_position": r[3], "is_primary_key": bool(r[4]), "is_foreign_key": False,
                }
                for r in c.execute(text(sql), params)
            ]

    def get_foreign_keys(self, table, schema=None):
        sql = """SELECT kcu.column_name, ccu.table_schema AS ref_schema, ccu.table_name AS ref_table, ccu.column_name AS ref_column
                 FROM information_schema.table_constraints tc
                 JOIN information_schema.key_column_usage kcu ON tc.constraint_name = kcu.constraint_name AND tc.constraint_schema = kcu.constraint_schema
                 JOIN information_schema.constraint_column_usage ccu ON tc.constraint_name = ccu.constraint_name AND tc.constraint_schema = ccu.constraint_schema
                 WHERE tc.constraint_type = 'FOREIGN KEY' AND kcu.table_name = :table"""
        params = {"table": table}
        if schema:
            sql += " AND kcu.table_schema = :schema"
            params["schema"] = schema
        with self.engine().connect() as c:
            return [
                {"column": r[0], "references_schema": r[1], "references_table": r[2], "references_column": r[3]}
                for r in c.execute(text(sql), params)
            ]

    def get_row_count(self, table, schema=None):
        target = f"{quote_identifier(schema)}.{quote_identifier(table)}" if schema else quote_identifier(table)
        with self.engine().connect() as c:
            return c.execute(text(f"SELECT COUNT(*) FROM {target}")).scalar()

    def iter_data(self, table, schema=None, columns=None, chunksize=None, limit=None):
        cols = ", ".join(quote_identifier(c) for c in columns) if columns else "*"
        target = f"{quote_identifier(schema)}.{quote_identifier(table)}" if schema else quote_identifier(table)
        sql = f"SELECT {cols} FROM {target}"
        if limit:
            sql += f" LIMIT {int(limit)}"
        return pd.read_sql(text(sql), self.engine(), chunksize=chunksize or settings.PROFILE_CHUNK_SIZE)
