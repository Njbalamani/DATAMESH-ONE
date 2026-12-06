import time
from urllib.parse import quote_plus

import pandas as pd
from django.conf import settings
from sqlalchemy import create_engine, event, text

from .base import quote_identifier


class MySQLConnector:
    dialect = "mysql"

    def __init__(self, data_source):
        self.data_source = data_source
        self.connection = data_source.connection
        self.timeout = settings.QUERY_TIMEOUT_SECONDS

    def engine(self):
        conn = self.connection
        password = quote_plus(conn.get_password())
        url = (
            f"mysql+pymysql://{quote_plus(conn.username)}:{password}"
            f"@{conn.host}:{conn.port or 3306}/{conn.database_name}"
        )
        engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 10})

        @event.listens_for(engine, "connect")
        def set_timeout(dbapi_conn, _):
            with dbapi_conn.cursor() as cur:
                cur.execute(f"SET SESSION max_execution_time={int(self.timeout * 1000)}")

        return engine

    def test(self):
        started = time.perf_counter()
        with self.engine().connect() as c:
            c.execute(text("SELECT 1"))
        return True, "Connection successful", round((time.perf_counter() - started) * 1000)

    def list_schemas(self):
        with self.engine().connect() as c:
            return [r[0] for r in c.execute(text("SELECT schema_name FROM information_schema.schemata ORDER BY schema_name"))]

    def list_tables(self, schema=None):
        sql = "SELECT table_schema, table_name, table_type FROM information_schema.tables"
        params = {}
        if schema:
            sql += " WHERE table_schema = :schema"
            params["schema"] = schema
        sql += " ORDER BY table_schema, table_name"
        with self.engine().connect() as c:
            return [{"schema": r[0], "name": r[1], "type": r[2]} for r in c.execute(text(sql), params)]

    def get_columns(self, table, schema=None):
        sql = """SELECT column_name, data_type, is_nullable, ordinal_position, column_key
                 FROM information_schema.columns WHERE table_name = :table"""
        params = {"table": table}
        if schema:
            sql += " AND table_schema = :schema"
            params["schema"] = schema
        sql += " ORDER BY ordinal_position"
        with self.engine().connect() as c:
            return [
                {
                    "name": r[0], "data_type": r[1], "nullable": r[2] == "YES",
                    "ordinal_position": r[3], "is_primary_key": r[4] == "PRI", "is_foreign_key": r[4] == "MUL",
                }
                for r in c.execute(text(sql), params)
            ]

    def get_foreign_keys(self, table, schema=None):
        sql = """SELECT kcu.column_name, ccu.table_schema, ccu.table_name, ccu.column_name
                 FROM information_schema.table_constraints tc
                 JOIN information_schema.key_column_usage kcu USING (constraint_name, constraint_schema)
                 JOIN information_schema.constraint_column_usage ccu USING (constraint_name, constraint_schema)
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
        target = f"{quote_identifier(schema, 'mysql')}.{quote_identifier(table, 'mysql')}" if schema else quote_identifier(table, "mysql")
        with self.engine().connect() as c:
            return c.execute(text(f"SELECT COUNT(*) FROM {target}")).scalar()

    def iter_data(self, table, schema=None, columns=None, chunksize=None, limit=None):
        cols = ", ".join(quote_identifier(c, "mysql") for c in columns) if columns else "*"
        target = f"{quote_identifier(schema, 'mysql')}.{quote_identifier(table, 'mysql')}" if schema else quote_identifier(table, "mysql")
        sql = f"SELECT {cols} FROM {target}"
        if limit:
            sql += f" LIMIT {int(limit)}"
        return pd.read_sql(text(sql), self.engine(), chunksize=chunksize or settings.PROFILE_CHUNK_SIZE)
