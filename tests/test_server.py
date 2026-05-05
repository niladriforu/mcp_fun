"""
Tests for the Customer Q&A MCP server.

Run with:  python -m pytest tests/ -v
"""

import json
import sys
from pathlib import Path

import pytest

# Make sure the project root is on sys.path so we can import server.py
sys.path.insert(0, str(Path(__file__).parent.parent))

import server as srv  # noqa: E402  (import after sys.path mutation)


# ---------------------------------------------------------------------------
# Data loading tests
# ---------------------------------------------------------------------------

class TestDataLoading:
    def test_products_loaded(self):
        assert len(srv.PRODUCTS) > 0, "PRODUCTS list must not be empty"

    def test_faq_loaded(self):
        assert len(srv.FAQ) > 0, "FAQ list must not be empty"

    def test_products_have_required_fields(self):
        required = {"id", "name", "category", "price", "description", "features", "tags"}
        for p in srv.PRODUCTS:
            missing = required - p.keys()
            assert not missing, f"Product {p.get('id')} is missing fields: {missing}"

    def test_faq_entries_have_required_fields(self):
        required = {"id", "question", "answer", "category", "tags"}
        for entry in srv.FAQ:
            missing = required - entry.keys()
            assert not missing, f"FAQ {entry.get('id')} is missing fields: {missing}"


# ---------------------------------------------------------------------------
# Helper utility tests
# ---------------------------------------------------------------------------

class TestHelpers:
    def test_keyword_match_case_insensitive(self):
        assert srv._keyword_match("CloudStore Pro", "cloudstore")
        assert srv._keyword_match("CloudStore Pro", "CLOUDSTORE")

    def test_keyword_match_no_match(self):
        assert not srv._keyword_match("CloudStore Pro", "zzznomatch")

    def test_product_matches_by_name(self):
        product = srv.PRODUCTS[0]  # CloudStore Pro
        assert srv._product_matches(product, "CloudStore")

    def test_product_matches_by_tag(self):
        product = next((p for p in srv.PRODUCTS if "storage" in p["tags"]), None)
        assert product is not None, "No product with 'storage' tag found in test data"
        assert srv._product_matches(product, "storage")

    def test_product_no_match(self):
        product = srv.PRODUCTS[0]
        assert not srv._product_matches(product, "zzznomatch99")

    def test_faq_matches_by_question(self):
        entry = srv.FAQ[0]  # "How do I get started?"
        assert srv._faq_matches(entry, "started")

    def test_faq_matches_by_answer(self):
        entry = next((e for e in srv.FAQ if "credit card" in e["answer"].lower()), None)
        assert entry is not None, "No FAQ entry mentioning 'credit card' found in test data"
        assert srv._faq_matches(entry, "credit card")

    def test_faq_no_match(self):
        entry = srv.FAQ[0]
        assert not srv._faq_matches(entry, "zzznomatch99")

    def test_format_product_contains_name(self):
        product = srv.PRODUCTS[0]
        formatted = srv._format_product(product)
        assert product["name"] in formatted
        assert product["id"] in formatted
        assert str(product["price"]) in formatted

    def test_format_faq_contains_question(self):
        entry = srv.FAQ[0]
        formatted = srv._format_faq(entry)
        assert entry["question"] in formatted
        assert entry["answer"] in formatted


# ---------------------------------------------------------------------------
# Tool handler tests (async)
# ---------------------------------------------------------------------------

class TestSearchProducts:
    @pytest.mark.asyncio
    async def test_search_found(self):
        result = await srv.handle_call_tool("search_products", {"keyword": "storage"})
        assert len(result) == 1
        assert "CloudStore Pro" in result[0].text

    @pytest.mark.asyncio
    async def test_search_no_match(self):
        result = await srv.handle_call_tool("search_products", {"keyword": "zzznomatch99"})
        assert "No products found" in result[0].text

    @pytest.mark.asyncio
    async def test_search_empty_keyword(self):
        result = await srv.handle_call_tool("search_products", {"keyword": ""})
        assert "provide a search keyword" in result[0].text.lower()

    @pytest.mark.asyncio
    async def test_search_case_insensitive(self):
        result = await srv.handle_call_tool("search_products", {"keyword": "ANALYTICS"})
        assert "AnalyticsHub" in result[0].text


class TestGetProduct:
    @pytest.mark.asyncio
    async def test_get_existing_product(self):
        result = await srv.handle_call_tool("get_product", {"product_id": "P001"})
        assert "CloudStore Pro" in result[0].text

    @pytest.mark.asyncio
    async def test_get_product_case_insensitive_id(self):
        result = await srv.handle_call_tool("get_product", {"product_id": "p001"})
        assert "CloudStore Pro" in result[0].text

    @pytest.mark.asyncio
    async def test_get_product_not_found(self):
        result = await srv.handle_call_tool("get_product", {"product_id": "P999"})
        assert "not found" in result[0].text.lower()

    @pytest.mark.asyncio
    async def test_get_product_shows_features(self):
        result = await srv.handle_call_tool("get_product", {"product_id": "P001"})
        text = result[0].text
        # Every feature should appear in the output
        product = next(p for p in srv.PRODUCTS if p["id"] == "P001")
        for feature in product["features"]:
            assert feature in text


class TestListCategories:
    @pytest.mark.asyncio
    async def test_list_categories_returns_all(self):
        result = await srv.handle_call_tool("list_categories", {})
        text = result[0].text
        expected_categories = {p["category"] for p in srv.PRODUCTS}
        for cat in expected_categories:
            assert cat in text


class TestSearchFaq:
    @pytest.mark.asyncio
    async def test_search_faq_found(self):
        result = await srv.handle_call_tool("search_faq", {"keyword": "cancel"})
        assert "cancel" in result[0].text.lower()

    @pytest.mark.asyncio
    async def test_search_faq_no_match(self):
        result = await srv.handle_call_tool("search_faq", {"keyword": "zzznomatch99"})
        assert "No FAQ entries found" in result[0].text

    @pytest.mark.asyncio
    async def test_search_faq_empty_keyword(self):
        result = await srv.handle_call_tool("search_faq", {"keyword": ""})
        assert "provide a search keyword" in result[0].text.lower()

    @pytest.mark.asyncio
    async def test_search_faq_billing_category(self):
        result = await srv.handle_call_tool("search_faq", {"keyword": "billing"})
        assert "Billing" in result[0].text


class TestGetFaq:
    @pytest.mark.asyncio
    async def test_get_existing_faq(self):
        result = await srv.handle_call_tool("get_faq", {"faq_id": "F001"})
        assert "get started" in result[0].text.lower()

    @pytest.mark.asyncio
    async def test_get_faq_case_insensitive_id(self):
        result = await srv.handle_call_tool("get_faq", {"faq_id": "f001"})
        assert "get started" in result[0].text.lower()

    @pytest.mark.asyncio
    async def test_get_faq_not_found(self):
        result = await srv.handle_call_tool("get_faq", {"faq_id": "F999"})
        assert "not found" in result[0].text.lower()


class TestUnknownTool:
    @pytest.mark.asyncio
    async def test_unknown_tool_name(self):
        result = await srv.handle_call_tool("nonexistent_tool", {})
        assert "Unknown tool" in result[0].text


# ---------------------------------------------------------------------------
# Resource handler tests (async)
# ---------------------------------------------------------------------------

class TestResources:
    @pytest.mark.asyncio
    async def test_list_resources_returns_two(self):
        resources = await srv.handle_list_resources()
        assert len(resources) == 2
        uris = {str(r.uri) for r in resources}
        assert "data://products" in uris
        assert "data://faq" in uris

    @pytest.mark.asyncio
    async def test_read_products_resource(self):
        content = await srv.handle_read_resource("data://products")
        products = json.loads(content)
        assert isinstance(products, list)
        assert len(products) == len(srv.PRODUCTS)

    @pytest.mark.asyncio
    async def test_read_faq_resource(self):
        content = await srv.handle_read_resource("data://faq")
        faq = json.loads(content)
        assert isinstance(faq, list)
        assert len(faq) == len(srv.FAQ)

    @pytest.mark.asyncio
    async def test_read_unknown_resource_raises(self):
        with pytest.raises(ValueError, match="Unknown resource URI"):
            await srv.handle_read_resource("data://unknown")


# ---------------------------------------------------------------------------
# Tool schema tests
# ---------------------------------------------------------------------------

class TestToolSchemas:
    @pytest.mark.asyncio
    async def test_all_tools_have_descriptions(self):
        tools = await srv.handle_list_tools()
        for tool in tools:
            assert tool.description, f"Tool {tool.name} has no description"

    @pytest.mark.asyncio
    async def test_tool_names(self):
        tools = await srv.handle_list_tools()
        tool_names = {t.name for t in tools}
        expected = {
            "search_products",
            "get_product",
            "list_categories",
            "search_faq",
            "get_faq",
        }
        assert tool_names == expected
