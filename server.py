"""
Customer Q&A MCP Server
========================
An example MCP (Model Context Protocol) server that connects an AI assistant
to product and FAQ data, enabling customers to ask natural-language questions
about your offerings.

Tools exposed:
  - search_products   : Search the product catalog by keyword
  - get_product       : Retrieve full details for a specific product
  - list_categories   : List all available product categories
  - search_faq        : Search FAQ entries by keyword
  - get_faq           : Retrieve a specific FAQ answer

Resources exposed:
  - data://products   : The full product catalog (JSON)
  - data://faq        : The full FAQ list (JSON)
"""

import json
import re
from pathlib import Path

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types
import asyncio

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

DATA_FILE = Path(__file__).parent / "data.json"

with DATA_FILE.open() as f:
    _data = json.load(f)

PRODUCTS: list[dict] = _data["products"]
FAQ: list[dict] = _data["faq"]


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _keyword_match(text: str, keyword: str) -> bool:
    """Return True if *keyword* appears (case-insensitive) anywhere in *text*."""
    return bool(re.search(re.escape(keyword), text, re.IGNORECASE))


def _product_matches(product: dict, keyword: str) -> bool:
    """Check whether a product record matches the search keyword."""
    searchable = " ".join([
        product.get("name", ""),
        product.get("description", ""),
        product.get("category", ""),
        " ".join(product.get("tags", [])),
        " ".join(product.get("features", [])),
    ])
    return _keyword_match(searchable, keyword)


def _faq_matches(entry: dict, keyword: str) -> bool:
    """Check whether a FAQ entry matches the search keyword."""
    searchable = " ".join([
        entry.get("question", ""),
        entry.get("answer", ""),
        entry.get("category", ""),
        " ".join(entry.get("tags", [])),
    ])
    return _keyword_match(searchable, keyword)


def _format_product(p: dict) -> str:
    features = "\n".join(f"  • {f}" for f in p.get("features", []))
    return (
        f"**{p['name']}** (ID: {p['id']})\n"
        f"Category : {p['category']}\n"
        f"Price    : ${p['price']:.2f}/month\n"
        f"Summary  : {p['description']}\n"
        f"Features :\n{features}"
    )


def _format_faq(entry: dict) -> str:
    return (
        f"**Q: {entry['question']}**\n"
        f"A: {entry['answer']}\n"
        f"Category: {entry['category']}"
    )


# ---------------------------------------------------------------------------
# MCP server definition
# ---------------------------------------------------------------------------

server = Server("customer-qa-server")


# -- Tool: list_tools -------------------------------------------------------

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="search_products",
            description=(
                "Search the product catalog by keyword. "
                "Returns a list of matching products with their names, "
                "categories, prices, and short descriptions."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "Search term (e.g. 'storage', 'analytics', 'security')",
                    }
                },
                "required": ["keyword"],
            },
        ),
        types.Tool(
            name="get_product",
            description=(
                "Retrieve the full details for a specific product by its ID "
                "(e.g. 'P001'). Returns name, category, price, description, "
                "and complete feature list."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "product_id": {
                        "type": "string",
                        "description": "The product ID (e.g. 'P001', 'P002')",
                    }
                },
                "required": ["product_id"],
            },
        ),
        types.Tool(
            name="list_categories",
            description="List all product categories available in the catalog.",
            inputSchema={"type": "object", "properties": {}},
        ),
        types.Tool(
            name="search_faq",
            description=(
                "Search the FAQ knowledge base by keyword. "
                "Returns matching questions and answers to help customers "
                "find information about billing, security, features, etc."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "Search term (e.g. 'cancel', 'payment', 'security')",
                    }
                },
                "required": ["keyword"],
            },
        ),
        types.Tool(
            name="get_faq",
            description="Retrieve a specific FAQ entry by its ID (e.g. 'F001').",
            inputSchema={
                "type": "object",
                "properties": {
                    "faq_id": {
                        "type": "string",
                        "description": "The FAQ entry ID (e.g. 'F001', 'F002')",
                    }
                },
                "required": ["faq_id"],
            },
        ),
    ]


# -- Tool: call_tool --------------------------------------------------------

@server.call_tool()
async def handle_call_tool(
    name: str, arguments: dict | None
) -> list[types.TextContent]:
    args = arguments or {}

    # ---- search_products --------------------------------------------------
    if name == "search_products":
        keyword = args.get("keyword", "").strip()
        if not keyword:
            return [types.TextContent(type="text", text="Please provide a search keyword.")]

        matches = [p for p in PRODUCTS if _product_matches(p, keyword)]
        if not matches:
            return [
                types.TextContent(
                    type="text",
                    text=f"No products found matching '{keyword}'.",
                )
            ]

        lines = [f"Found {len(matches)} product(s) matching '{keyword}':\n"]
        for p in matches:
            desc = p["description"]
            summary = desc[:100] + ("..." if len(desc) > 100 else "")
            lines.append(
                f"• **{p['name']}** ({p['category']}) — ${p['price']:.2f}/mo\n"
                f"  {summary}\n"
                f"  ID: {p['id']}"
            )
        return [types.TextContent(type="text", text="\n".join(lines))]

    # ---- get_product -------------------------------------------------------
    if name == "get_product":
        product_id = args.get("product_id", "").strip().upper()
        product = next((p for p in PRODUCTS if p["id"] == product_id), None)
        if product is None:
            return [
                types.TextContent(
                    type="text",
                    text=f"Product '{product_id}' not found. "
                         f"Valid IDs: {', '.join(p['id'] for p in PRODUCTS)}",
                )
            ]
        return [types.TextContent(type="text", text=_format_product(product))]

    # ---- list_categories --------------------------------------------------
    if name == "list_categories":
        categories: dict[str, list[str]] = {}
        for p in PRODUCTS:
            cat = p["category"]
            categories.setdefault(cat, []).append(p["name"])

        lines = ["Available product categories:\n"]
        for cat, names in sorted(categories.items()):
            lines.append(f"• **{cat}**: {', '.join(names)}")
        return [types.TextContent(type="text", text="\n".join(lines))]

    # ---- search_faq -------------------------------------------------------
    if name == "search_faq":
        keyword = args.get("keyword", "").strip()
        if not keyword:
            return [types.TextContent(type="text", text="Please provide a search keyword.")]

        matches = [e for e in FAQ if _faq_matches(e, keyword)]
        if not matches:
            return [
                types.TextContent(
                    type="text",
                    text=f"No FAQ entries found matching '{keyword}'.",
                )
            ]

        lines = [f"Found {len(matches)} FAQ entry/entries matching '{keyword}':\n"]
        for entry in matches:
            lines.append(_format_faq(entry))
            lines.append("")  # blank separator
        return [types.TextContent(type="text", text="\n".join(lines))]

    # ---- get_faq ----------------------------------------------------------
    if name == "get_faq":
        faq_id = args.get("faq_id", "").strip().upper()
        entry = next((e for e in FAQ if e["id"] == faq_id), None)
        if entry is None:
            return [
                types.TextContent(
                    type="text",
                    text=f"FAQ entry '{faq_id}' not found. "
                         f"Valid IDs: {', '.join(e['id'] for e in FAQ)}",
                )
            ]
        return [types.TextContent(type="text", text=_format_faq(entry))]

    return [types.TextContent(type="text", text=f"Unknown tool: {name}")]


# -- Resources --------------------------------------------------------------

@server.list_resources()
async def handle_list_resources() -> list[types.Resource]:
    return [
        types.Resource(
            uri="data://products",
            name="Product Catalog",
            description="Full JSON catalog of all available products.",
            mimeType="application/json",
        ),
        types.Resource(
            uri="data://faq",
            name="FAQ Knowledge Base",
            description="Full JSON list of frequently asked questions and answers.",
            mimeType="application/json",
        ),
    ]


@server.read_resource()
async def handle_read_resource(uri: types.AnyUrl) -> str:
    uri_str = str(uri)
    if uri_str == "data://products":
        return json.dumps(PRODUCTS, indent=2)
    if uri_str == "data://faq":
        return json.dumps(FAQ, indent=2)
    raise ValueError(f"Unknown resource URI: {uri_str}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(main())
