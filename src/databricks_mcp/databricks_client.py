"""Databricks connectivity and query helpers."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Generator

from databricks import sql as dbsql
from databricks.sql.client import Connection, Cursor
from dotenv import load_dotenv

load_dotenv()


class DatabricksConfig:
    """Reads Databricks connection settings from environment variables."""

    def __init__(self) -> None:
        self.server_hostname: str = self._require("DATABRICKS_SERVER_HOSTNAME")
        self.http_path: str = self._require("DATABRICKS_HTTP_PATH")
        self.access_token: str = self._require("DATABRICKS_TOKEN")
        self.catalog: str | None = os.getenv("DATABRICKS_CATALOG") or None
        self.schema: str | None = os.getenv("DATABRICKS_SCHEMA") or None

    @staticmethod
    def _require(key: str) -> str:
        value = os.getenv(key)
        if not value:
            raise EnvironmentError(
                f"Required environment variable '{key}' is not set. "
                "Copy .env.example to .env and fill in the values."
            )
        return value


class DatabricksClient:
    """Thin wrapper around the Databricks SQL connector.

    Opens a new connection per context-manager call so the server stays
    stateless and connection problems are isolated per request.
    """

    def __init__(self, config: DatabricksConfig | None = None) -> None:
        self.config = config or DatabricksConfig()

    @contextmanager
    def _connect(self) -> Generator[Connection, None, None]:
        """Yield an open Databricks SQL connection."""
        conn: Connection = dbsql.connect(
            server_hostname=self.config.server_hostname,
            http_path=self.config.http_path,
            access_token=self.config.access_token,
            catalog=self.config.catalog,
            schema=self.config.schema,
        )
        try:
            yield conn
        finally:
            conn.close()

    def _execute(self, query: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        """Run *query* and return results as a list of dicts."""
        with self._connect() as conn:
            cursor: Cursor = conn.cursor()
            try:
                cursor.execute(query, params or [])
                columns = [desc[0] for desc in cursor.description] if cursor.description else []
                rows = cursor.fetchall()
                return [dict(zip(columns, row)) for row in rows]
            finally:
                cursor.close()

    # ------------------------------------------------------------------
    # Public helpers used by the MCP tools
    # ------------------------------------------------------------------

    def list_catalogs(self) -> list[str]:
        """Return all catalogs visible to the current identity."""
        rows = self._execute("SHOW CATALOGS")
        return [r.get("catalog", "") for r in rows]

    def list_schemas(self, catalog: str | None = None) -> list[dict[str, str]]:
        """Return schemas in *catalog* (or the default catalog)."""
        if catalog:
            rows = self._execute(f"SHOW SCHEMAS IN `{catalog}`")
        else:
            rows = self._execute("SHOW SCHEMAS")
        return [{"catalog": r.get("catalog", catalog or ""), "schema": r.get("databaseName", r.get("namespace", ""))} for r in rows]

    def list_tables(self, schema: str | None = None, catalog: str | None = None) -> list[dict[str, str]]:
        """Return tables in *schema* / *catalog*."""
        if catalog and schema:
            sql = f"SHOW TABLES IN `{catalog}`.`{schema}`"
        elif schema:
            sql = f"SHOW TABLES IN `{schema}`"
        else:
            sql = "SHOW TABLES"
        rows = self._execute(sql)
        return [
            {
                "catalog": r.get("catalog", ""),
                "schema": r.get("database", r.get("namespace", "")),
                "table": r.get("tableName", ""),
                "is_temporary": str(r.get("isTemporary", False)),
            }
            for r in rows
        ]

    def describe_table(self, table: str, schema: str | None = None, catalog: str | None = None) -> list[dict[str, str]]:
        """Return column metadata for *table*."""
        full_name = _qualify(table, schema, catalog)
        rows = self._execute(f"DESCRIBE TABLE {full_name}")
        return [
            {
                "column": r.get("col_name", ""),
                "data_type": r.get("data_type", ""),
                "comment": r.get("comment", ""),
            }
            for r in rows
            if r.get("col_name", "").strip()  # skip blank separator rows
        ]

    def sample_table(self, table: str, schema: str | None = None, catalog: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        """Return up to *limit* sample rows from *table*."""
        full_name = _qualify(table, schema, catalog)
        return self._execute(f"SELECT * FROM {full_name} LIMIT {int(limit)}")

    def run_query(self, sql: str, limit: int = 200) -> list[dict[str, Any]]:
        """Execute an arbitrary *sql* statement and return up to *limit* rows.

        A LIMIT clause is injected when the statement looks like a SELECT and
        has no existing LIMIT, to guard against runaway scans.
        """
        trimmed = sql.strip().rstrip(";")
        if trimmed.upper().startswith("SELECT") and "LIMIT" not in trimmed.upper():
            trimmed = f"{trimmed} LIMIT {int(limit)}"
        return self._execute(trimmed)

    def get_table_stats(self, table: str, schema: str | None = None, catalog: str | None = None) -> dict[str, Any]:
        """Return basic statistics (row count) for *table*."""
        full_name = _qualify(table, schema, catalog)
        rows = self._execute(f"SELECT COUNT(*) AS row_count FROM {full_name}")
        return rows[0] if rows else {}


def _qualify(table: str, schema: str | None, catalog: str | None) -> str:
    """Build a fully-qualified table identifier."""
    if catalog and schema:
        return f"`{catalog}`.`{schema}`.`{table}`"
    if schema:
        return f"`{schema}`.`{table}`"
    return f"`{table}`"
