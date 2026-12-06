from django.conf import settings
from sqlalchemy import text

from .base import BaseConnector, quote_identifier
from .file import FileConnector
from .mysql import MySQLConnector
from .postgres import PostgresConnector
from .rest import RestConnector


class _ManagedConnection:
    @property
    def host(self):
        return settings.MANAGED_DB_HOST

    @property
    def port(self):
        return settings.MANAGED_DB_PORT

    @property
    def database_name(self):
        return settings.MANAGED_DB_NAME

    @property
    def username(self):
        return settings.MANAGED_DB_USER

    def get_password(self):
        return settings.MANAGED_DB_PASSWORD


class ManagedConnector(PostgresConnector):
    dialect = "managed"

    def __init__(self, data_source=None):
        self.data_source = data_source
        self.connection = _ManagedConnection()
        self.timeout = settings.QUERY_TIMEOUT_SECONDS

    def ensure_schema(self):
        schema = quote_identifier(settings.MANAGED_SCHEMA)
        with self.engine().begin() as connection:
            connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))


def get_connector(data_source):
    mapping = {
        "POSTGRES": PostgresConnector,
        "MYSQL": MySQLConnector,
        "CSV": FileConnector,
        "EXCEL": FileConnector,
        "REST_API": RestConnector,
        "MANAGED": ManagedConnector,
    }
    connector = mapping.get(data_source.source_type)
    if not connector:
        raise ValueError(f"Unsupported data source type: {data_source.source_type}")
    return connector(data_source)


__all__ = ["BaseConnector", "get_connector", "ManagedConnector"]
