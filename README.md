# mcp_fun — Customer Q&A MCP Server

> **Learn how to build a [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server
> that connects an AI assistant to your own data so customers can ask natural-language questions
> about your products, pricing, and policies.**

---

## What Is MCP?

The **Model Context Protocol** is an open standard that lets you expose your data and business
logic as *tools* and *resources* that any MCP-compatible AI host (Claude Desktop, Cursor, etc.)
can call. Think of it as a plug-in system for AI: you write the server once, and any compliant
AI client can discover and use it automatically.

```
Customer ──ask question──► AI host (Claude/Cursor) ──call tool──► MCP Server ──query──► Your Data
                                                    ◄──result────               ◄──result──
```

---

## Project Structure

```
mcp_fun/
├── server.py        # MCP server – tools & resources
├── data.json        # Sample product catalog + FAQ knowledge base
├── requirements.txt # Python dependencies (mcp SDK)
├── tests/
│   └── test_server.py  # pytest test suite
└── README.md
```

---

## Quick Start

### 1. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Run the server (stdio transport)

```bash
python server.py
```

The server starts and listens on **stdin/stdout** using the MCP stdio transport.
You won't see any output until a client connects — that's expected.

### 3. Connect with Claude Desktop (or any MCP client)

Add an entry to your Claude Desktop `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "customer-qa": {
      "command": "python",
      "args": ["/absolute/path/to/mcp_fun/server.py"]
    }
  }
}
```

Restart Claude Desktop. You will now see the **customer-qa** server listed and its tools
available to Claude.

---

## Tools Exposed

| Tool | Description |
|------|-------------|
| `search_products` | Search the product catalog by keyword |
| `get_product` | Get full details for a product by ID (e.g. `P001`) |
| `list_categories` | List all product categories |
| `search_faq` | Search the FAQ knowledge base by keyword |
| `get_faq` | Get a specific FAQ entry by ID (e.g. `F001`) |

## Resources Exposed

| Resource URI | Description |
|---|---|
| `data://products` | Full product catalog (JSON) |
| `data://faq` | Full FAQ knowledge base (JSON) |

---

## Example Questions You Can Ask the AI

Once connected, customers can ask:

- *"What storage products do you offer?"*
- *"How much does AnalyticsHub cost per month?"*
- *"Do you offer a free trial?"*
- *"Can I cancel my subscription at any time?"*
- *"What security certifications do you have?"*
- *"Do you have discounts for nonprofits?"*

The AI will automatically call the right MCP tools and synthesize a helpful answer from
the returned data.

---

## Customising for Your Own Data

1. **Replace `data.json`** with your own products, services, or knowledge base.
   Keep the same JSON structure or update the server code to match your schema.

2. **Add more tools** in `server.py` by:
   - Decorating a new handler with `@server.list_tools()` (add entries to the returned list)
   - Adding a branch in `@server.call_tool()` for the new tool name

3. **Connect to a real database** — replace the in-memory list lookups with calls to your
   database, REST API, or search service (Elasticsearch, Postgres full-text search, etc.).

4. **Change the transport** — this example uses stdio (great for local desktop clients).
   To expose the server over HTTP/SSE instead, replace `stdio_server` with
   `mcp.server.sse.SseServerTransport`.

---

## Running Tests

```bash
pip install pytest pytest-asyncio
python -m pytest tests/ -v
```

All 37 tests should pass ✓

---

## How the Code Works (Step-by-Step)

```python
# 1. Create the server
server = Server("customer-qa-server")

# 2. Declare the tools customers can trigger
@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    return [types.Tool(name="search_products", ...)]

# 3. Implement tool logic
@server.call_tool()
async def handle_call_tool(name, arguments):
    if name == "search_products":
        matches = [p for p in PRODUCTS if keyword in p["name"]]
        return [types.TextContent(type="text", text=str(matches))]

# 4. Optionally expose raw data as resources
@server.list_resources()
async def handle_list_resources():
    return [types.Resource(uri="data://products", ...)]

# 5. Start the server
async with stdio_server() as (read, write):
    await server.run(read, write, server.create_initialization_options())
```

---

## Learn More

- [MCP Documentation](https://modelcontextprotocol.io/docs)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Claude Desktop MCP Guide](https://modelcontextprotocol.io/quickstart/user)