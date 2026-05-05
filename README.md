# Databricks MCP Server

A [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server written in Python that sits on top of your Databricks datasets and lets customers ask natural-language questions about their data through any MCP-compatible AI client (Claude Desktop, Cursor, etc.).

---

## Features

| MCP Tool | Description |
|---|---|
| `list_catalogs` | List all Unity Catalog catalogs visible to the current user |
| `list_schemas` | List schemas inside a catalog |
| `list_tables` | List tables inside a schema |
| `describe_table` | Return column names, data types, and comments for a table |
| `sample_table` | Fetch a small sample of rows to understand the data |
| `run_query` | Execute a read-only `SELECT` statement and return results |
| `get_table_stats` | Return basic statistics (row count) for a table |

---

## Prerequisites

- Python ≥ 3.10
- A running [Databricks SQL Warehouse](https://docs.databricks.com/en/compute/sql-warehouse/index.html)
- A Databricks [Personal Access Token](https://docs.databricks.com/en/dev-tools/auth/pat.html)

---

## Quickstart

### 1. Clone and install

```bash
git clone https://github.com/niladriforu/mcp_fun.git
cd mcp_fun
pip install -e .
```

### 2. Configure credentials

```bash
cp .env.example .env
# Edit .env and fill in DATABRICKS_SERVER_HOSTNAME, DATABRICKS_HTTP_PATH, DATABRICKS_TOKEN
```

| Variable | Required | Description |
|---|---|---|
| `DATABRICKS_SERVER_HOSTNAME` | ✅ | Workspace hostname, e.g. `adb-1234567890.7.azuredatabricks.net` |
| `DATABRICKS_HTTP_PATH` | ✅ | SQL warehouse HTTP path, e.g. `/sql/1.0/warehouses/abc123` |
| `DATABRICKS_TOKEN` | ✅ | Personal Access Token |
| `DATABRICKS_CATALOG` | ⬜ | Default catalog (optional) |
| `DATABRICKS_SCHEMA` | ⬜ | Default schema (optional) |

### 3. Run the server

```bash
databricks-mcp
```

The server communicates over **stdio** (standard input/output), which is the default transport used by Claude Desktop and most MCP clients.

---

## Integration with Claude Desktop

Add the following to your `claude_desktop_config.json` (usually at `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

```json
{
  "mcpServers": {
    "databricks": {
      "command": "databricks-mcp",
      "env": {
        "DATABRICKS_SERVER_HOSTNAME": "adb-xxxx.azuredatabricks.net",
        "DATABRICKS_HTTP_PATH": "/sql/1.0/warehouses/abc123",
        "DATABRICKS_TOKEN": "dapiXXXXXXXXXXXXXXXX"
      }
    }
  }
}
```

Restart Claude Desktop and you will see the Databricks tools available in the tool panel.

---

## Project structure

```
mcp_fun/
├── .env.example                   # Template for environment variables
├── pyproject.toml                 # Package metadata & dependencies
├── src/
│   └── databricks_mcp/
│       ├── __init__.py
│       ├── databricks_client.py   # Databricks SQL connector wrapper
│       └── server.py              # MCP server & tool definitions
└── tests/
    └── test_server.py             # Unit tests (15 tests, all mocked)
```

---

## Running tests

```bash
pip install -e ".[dev]"
pytest
```

---

## Security notes

- Only `SELECT` statements are accepted by the `run_query` tool; write operations are blocked at the server level.
- Row limits are enforced server-side (`LIMIT` injection) to prevent runaway scans.
- Credentials are read from environment variables and never logged.
