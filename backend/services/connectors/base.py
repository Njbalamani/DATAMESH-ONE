import re

from django.conf import settings

IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_$-]*$")


def safe_identifier(value):
    if not value or not IDENTIFIER_RE.match(str(value)):
        raise ValueError(f"Unsafe SQL identifier: {value!r}")
    return str(value)


def quote_identifier(value, dialect="ansi"):
    value = safe_identifier(value)
    char = "`" if dialect == "mysql" else '"'
    return f"{char}{value}{char}"


class BaseConnector:
    dialect = "ansi"

    def __init__(self, data_source):
        self.data_source = data_source
        self.connection = data_source.connection
        self.timeout = settings.QUERY_TIMEOUT_SECONDS

    def test(self):
        raise NotImplementedError

    def list_schemas(self):
        raise NotImplementedError

    def list_tables(self, schema=None):
        raise NotImplementedError

    def get_columns(self, table, schema=None):
        raise NotImplementedError

    def get_foreign_keys(self, table, schema=None):
        return []

    def get_row_count(self, table, schema=None):
        raise NotImplementedError

    def iter_data(self, table, schema=None, columns=None, chunksize=None, limit=None):
        raise NotImplementedError
