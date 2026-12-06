import time

import pandas as pd
import requests
from django.conf import settings

from services.crypto import decrypt_json


class RestConnector:
    dialect = "rest"

    def __init__(self, data_source):
        self.data_source = data_source
        self.connection = data_source.connection
        self.url = self.connection.api_url
        self.headers = decrypt_json(self.connection.api_headers_encrypted)
        self.timeout = settings.QUERY_TIMEOUT_SECONDS
        self.table = "api_response"

    def _fetch(self):
        response = requests.get(self.url, headers=self.headers, timeout=self.timeout)
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, list):
            records = payload
        elif isinstance(payload, dict):
            records = payload.get("results") or payload.get("data") or payload.get("items") or [payload]
        else:
            records = [{"value": payload}]
        return pd.json_normalize(records)

    def test(self):
        started = time.perf_counter()
        frame = self._fetch()
        return True, f"API reachable ({len(frame.columns)} fields detected)", round((time.perf_counter() - started) * 1000)

    def list_schemas(self):
        return ["api"]

    def list_tables(self, schema=None):
        return [{"schema": "api", "name": self.table, "type": "REST"}]

    def get_columns(self, table=None, schema=None):
        frame = self._fetch()
        return [
            {
                "name": str(name),
                "data_type": str(frame[name].dtype),
                "nullable": bool(frame[name].isna().any()),
                "ordinal_position": pos,
                "is_primary_key": False,
                "is_foreign_key": False,
            }
            for pos, name in enumerate(frame.columns, start=1)
        ]

    def get_foreign_keys(self, table=None, schema=None):
        return []

    def get_row_count(self, table=None, schema=None):
        return len(self._fetch())

    def iter_data(self, table=None, schema=None, columns=None, chunksize=None, limit=None):
        frame = self._fetch()
        if columns:
            frame = frame[columns]
        if limit:
            frame = frame.head(limit)
        chunk_size = chunksize or settings.PROFILE_CHUNK_SIZE
        for start in range(0, len(frame), chunk_size):
            yield frame.iloc[start : start + chunk_size]
