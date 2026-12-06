import re
from pathlib import Path

import pandas as pd
from django.conf import settings

from .base import safe_identifier


class FileConnector:
    dialect = "file"

    def __init__(self, data_source):
        self.data_source = data_source
        self.connection = data_source.connection
        self.path = self.connection.file.path if self.connection.file else None
        if not self.path:
            raise ValueError("No file uploaded for this data source.")
        self.is_excel = data_source.source_type == "EXCEL"
        stem = Path(self.connection.file.name).stem
        sanitized = re.sub(r"\W+", "_", stem).strip("_") or "file_data"
        self.table = safe_identifier(sanitized)[:60].lower()

    def _read(self, **kwargs):
        if self.is_excel:
            return pd.read_excel(self.path, **kwargs)
        return pd.read_csv(self.path, **kwargs)

    def test(self):
        frame = self._read(nrows=5)
        return True, f"File readable ({len(frame.columns)} columns detected)", 0

    def list_schemas(self):
        return ["file"]

    def list_tables(self, schema=None):
        return [{"schema": "file", "name": self.table, "type": "FILE"}]

    def get_columns(self, table=None, schema=None):
        frame = self._read(nrows=5)
        result = []
        for position, name in enumerate(frame.columns, start=1):
            result.append(
                {
                    "name": str(name),
                    "data_type": str(frame[name].dtype),
                    "nullable": bool(frame[name].isna().any()),
                    "ordinal_position": position,
                    "is_primary_key": False,
                    "is_foreign_key": False,
                }
            )
        return result

    def get_foreign_keys(self, table=None, schema=None):
        return []

    def get_row_count(self, table=None, schema=None):
        total = 0
        for chunk in self.iter_data(chunksize=settings.PROFILE_CHUNK_SIZE):
            total += len(chunk)
        return total

    def iter_data(self, table=None, schema=None, columns=None, chunksize=None, limit=None):
        chunksize = chunksize or settings.PROFILE_CHUNK_SIZE
        if self.is_excel:
            frame = self._read()
            if columns:
                frame = frame[columns]
            if limit:
                frame = frame.head(limit)
            yield frame
        else:
            reader = pd.read_csv(self.path, chunksize=chunksize)
            remaining = limit
            for chunk in reader:
                if columns:
                    chunk = chunk[columns]
                if remaining is not None:
                    chunk = chunk.head(remaining)
                    remaining -= len(chunk)
                yield chunk
                if remaining is not None and remaining <= 0:
                    break
