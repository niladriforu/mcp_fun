"""MCP server exposing Databricks dataset tools.

Run with:
    databricks-mcp          # uses stdio transport (default for Claude Desktop)
    python -m databricks_mcp.server
"""

from __future__ import annotations

import json
import logging
from typing import Any

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from databricks_mcp.databricks_client import DatabricksClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Server setup
# ---------------------------------------------------------------------------

app = Server("databricks-mcp")
_client: DatabricksClient | None = None


def _get_client() -> DatabricksClient:
    global _client
    if _client is None:
        _client = DatabricksClient()
    return _client


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

TOOLS: list[types.Tool] = [
    types.Tool(
        name="list_catalogs",
        description=(
            "List all Databricks catalogs that are accessible to the current user. "
            "Use this as a starting point to explore what data is available."
        ),
        inputSchema={
            "type": "object",
            "properties": {},
            "required": [],
        },
    ),
    types.Tool(
        name="list_schemas",
        description=(
            "List all schemas (databases) inside a Databricks catalog. "
            "If no catalog is provided the workspace default catalog is used."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "catalog": {
                    "type": "string",
                    "description": "Optional catalog name. Defaults to the workspace default catalog.",
                }
            },
            "required": [],
        },
    ),
    types.Tool(
        name="list_tables",
        description=(
            "List tables available in a Databricks schema. "
            "Provide schema and optionally catalog to narrow down the result."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "schema": {
                    "type": "string",
                    "description": "Schema (database) name.",
                },
                "catalog": {
                    "type": "string",
                    "description": "Catalog name (optional).",
                },
            },
            "required": [],
        },
    ),
    types.Tool(
        name="describe_table",
        description=(
            "Return the column names, data types, and comments for a Databricks table. "
            "Use this to understand the structure of a table before querying it."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "table": {
                    "type": "string",
                    "description": "Table name (unqualified).",
                },
                "schema": {
                    "type": "string",
                    "description": "Schema (database) that contains the table (optional).",
                },
                "catalog": {
                    "type": "string",
                    "description": "Catalog that contains the schema (optional).",
                },
            },
            "required": ["table"],
        },
    ),
    types.Tool(
        name="sample_table",
        description=(
            "Return a small sample of rows from a Databricks table so you can "
            "understand the data format and typical values."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "table": {
                    "type": "string",
                    "description": "Table name (unqualified).",
                },
                "schema": {
                    "type": "string",
                    "description": "Schema (database) that contains the table (optional).",
                },
                "catalog": {
                    "type": "string",
                    "description": "Catalog that contains the schema (optional).",
                },
                "limit": {
                    "type": "integer",
                    "description": "Number of rows to return (default: 10, max: 100).",
                    "default": 10,
                    "minimum": 1,
                    "maximum": 100,
                },
            },
            "required": ["table"],
        },
    ),
    types.Tool(
        name="run_query",
        description=(
            "Execute a read-only SQL SELECT query against Databricks and return the results. "
            "Only SELECT statements are allowed. A LIMIT is automatically applied if absent. "
            "Use describe_table first to understand the schema before writing queries."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "sql": {
                    "type": "string",
                    "description": "A SQL SELECT statement to execute.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum rows to return (default: 200, max: 1000).",
                    "default": 200,
                    "minimum": 1,
                    "maximum": 1000,
                },
            },
            "required": ["sql"],
        },
    ),
    types.Tool(
        name="get_table_stats",
        description=(
            "Return basic statistics for a Databricks table, including the total row count."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "table": {
                    "type": "string",
                    "description": "Table name (unqualified).",
                },
                "schema": {
                    "type": "string",
                    "description": "Schema (database) that contains the table (optional).",
                },
                "catalog": {
                    "type": "string",
                    "description": "Catalog that contains the schema (optional).",
                },
            },
            "required": ["table"],
        },
    ),
]


# ---------------------------------------------------------------------------
# MCP handlers
# ---------------------------------------------------------------------------


@app.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    return TOOLS


@app.call_tool()
async def handle_call_tool(name: str, arguments: dict[str, Any]) -> list[types.TextContent]:
    """Dispatch a tool call to the appropriate Databricks helper."""
    try:
        result = _dispatch(name, arguments)
        return [types.TextContent(type="text", text=json.dumps(result, default=str, indent=2))]
    except EnvironmentError as exc:
        # Configuration errors – surface clearly to the caller
        return [types.TextContent(type="text", text=f"Configuration error: {exc}")]
    except Exception as exc:  # noqa: BLE001
        logger.exception("Tool '%s' raised an unexpected error", name)
        return [types.TextContent(type="text", text=f"Error executing '{name}': {exc}")]


def _dispatch(name: str, args: dict[str, Any]) -> Any:
    client = _get_client()

    if name == "list_catalogs":
        return client.list_catalogs()

    if name == "list_schemas":
        return client.list_schemas(catalog=args.get("catalog"))

    if name == "list_tables":
        return client.list_tables(schema=args.get("schema"), catalog=args.get("catalog"))

    if name == "describe_table":
        return client.describe_table(
            table=args["table"],
            schema=args.get("schema"),
            catalog=args.get("catalog"),
        )

    if name == "sample_table":
        limit = min(int(args.get("limit", 10)), 100)
        return client.sample_table(
            table=args["table"],
            schema=args.get("schema"),
            catalog=args.get("catalog"),
            limit=limit,
        )

    if name == "run_query":
        sql: str = args["sql"].strip()
        if not sql.upper().startswith("SELECT"):
            raise ValueError("Only SELECT statements are permitted.")
        limit = min(int(args.get("limit", 200)), 1000)
        return client.run_query(sql=sql, limit=limit)

    if name == "get_table_stats":
        return client.get_table_stats(
            table=args["table"],
            schema=args.get("schema"),
            catalog=args.get("catalog"),
        )

    raise ValueError(f"Unknown tool: '{name}'")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def _run() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def main() -> None:
    import asyncio

    asyncio.run(_run())


if __name__ == "__main__":
    main()
