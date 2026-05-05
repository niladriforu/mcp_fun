"""Tests for the Databricks MCP server."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from databricks_mcp.databricks_client import DatabricksClient, DatabricksConfig, _qualify
from databricks_mcp.server import _dispatch


# ---------------------------------------------------------------------------
# _qualify helper
# ---------------------------------------------------------------------------


def test_qualify_table_only():
    assert _qualify("my_table", None, None) == "`my_table`"


def test_qualify_schema_and_table():
    assert _qualify("my_table", "my_schema", None) == "`my_schema`.`my_table`"


def test_qualify_catalog_schema_table():
    assert _qualify("my_table", "my_schema", "my_catalog") == "`my_catalog`.`my_schema`.`my_table`"


# ---------------------------------------------------------------------------
# DatabricksClient (mocked connection)
# ---------------------------------------------------------------------------


@pytest.fixture()
def mock_client():
    """Return a DatabricksClient whose _execute method is mocked."""
    config = MagicMock(spec=DatabricksConfig)
    config.server_hostname = "host"
    config.http_path = "/sql/1.0/warehouses/abc"
    config.access_token = "token"
    config.catalog = None
    config.schema = None
    client = DatabricksClient(config=config)
    return client


def test_list_catalogs(mock_client):
    with patch.object(mock_client, "_execute", return_value=[{"catalog": "main"}, {"catalog": "hive_metastore"}]):
        result = mock_client.list_catalogs()
    assert result == ["main", "hive_metastore"]


def test_list_tables(mock_client):
    fake_rows = [{"database": "default", "tableName": "sales", "isTemporary": False, "catalog": "main"}]
    with patch.object(mock_client, "_execute", return_value=fake_rows):
        result = mock_client.list_tables(schema="default")
    assert result[0]["table"] == "sales"
    assert result[0]["schema"] == "default"


def test_describe_table(mock_client):
    fake_rows = [
        {"col_name": "id", "data_type": "int", "comment": "primary key"},
        {"col_name": "", "data_type": "", "comment": ""},  # separator row – should be filtered
        {"col_name": "name", "data_type": "string", "comment": ""},
    ]
    with patch.object(mock_client, "_execute", return_value=fake_rows):
        result = mock_client.describe_table("customers")
    assert len(result) == 2
    assert result[0]["column"] == "id"
    assert result[1]["column"] == "name"


def test_sample_table(mock_client):
    fake_rows = [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]
    with patch.object(mock_client, "_execute", return_value=fake_rows) as mock_exec:
        result = mock_client.sample_table("customers", limit=5)
    mock_exec.assert_called_once_with("SELECT * FROM `customers` LIMIT 5")
    assert len(result) == 2


def test_run_query_adds_limit(mock_client):
    with patch.object(mock_client, "_execute", return_value=[]) as mock_exec:
        mock_client.run_query("SELECT * FROM orders", limit=50)
    call_arg = mock_exec.call_args[0][0]
    assert "LIMIT 50" in call_arg


def test_run_query_respects_existing_limit(mock_client):
    query = "SELECT * FROM orders LIMIT 10"
    with patch.object(mock_client, "_execute", return_value=[]) as mock_exec:
        mock_client.run_query(query, limit=200)
    call_arg = mock_exec.call_args[0][0]
    # Should not double-add LIMIT
    assert call_arg.upper().count("LIMIT") == 1


def test_get_table_stats(mock_client):
    with patch.object(mock_client, "_execute", return_value=[{"row_count": 42}]):
        result = mock_client.get_table_stats("orders")
    assert result == {"row_count": 42}


# ---------------------------------------------------------------------------
# _dispatch (server-level routing)
# ---------------------------------------------------------------------------


@pytest.fixture()
def patched_client(mock_client):
    """Patch _get_client so _dispatch uses our mock."""
    with patch("databricks_mcp.server._get_client", return_value=mock_client):
        yield mock_client


def test_dispatch_list_catalogs(patched_client):
    patched_client.list_catalogs = MagicMock(return_value=["main"])
    result = _dispatch("list_catalogs", {})
    assert result == ["main"]


def test_dispatch_run_query_rejects_non_select(patched_client):
    with pytest.raises(ValueError, match="Only SELECT"):
        _dispatch("run_query", {"sql": "DROP TABLE foo"})


def test_dispatch_run_query_limit_capped(patched_client):
    patched_client.run_query = MagicMock(return_value=[])
    _dispatch("run_query", {"sql": "SELECT 1", "limit": 9999})
    patched_client.run_query.assert_called_once_with(sql="SELECT 1", limit=1000)


def test_dispatch_sample_table_limit_capped(patched_client):
    patched_client.sample_table = MagicMock(return_value=[])
    _dispatch("sample_table", {"table": "t", "limit": 999})
    patched_client.sample_table.assert_called_once_with(table="t", schema=None, catalog=None, limit=100)


def test_dispatch_unknown_tool(patched_client):
    with pytest.raises(ValueError, match="Unknown tool"):
        _dispatch("does_not_exist", {})
