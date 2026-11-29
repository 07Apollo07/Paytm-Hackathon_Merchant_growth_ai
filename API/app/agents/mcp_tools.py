"""Paytm MCP tools as LangChain tools, through the MCP 2.x client.

    PAYTM_MCP_URL=internal  (default) connect in-process to app/paytm_mcp.py (no network)
    PAYTM_MCP_URL=<url>     any Paytm MCP endpoint, e.g. http://localhost:8000/mcp/paytm/ or a
                            LiteLLM MCP gateway URL, so a real Paytm MCP can be swapped in later.

The `mid` argument is removed from every tool schema and filled in by us, so an agent can only
read the merchant it is serving. (langchain-mcp-adapters would do this too, but it pins mcp<2.)
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import AsyncIterator

from langchain_core.tools import BaseTool, StructuredTool
from mcp import Client

from .. import config

# Paytm MCP tools that only read. Saakh never moves money, so agents get these and nothing else for
# now. Money-moving tools (refunds, links, subscriptions) need a merchant-approval step first.
READ_ONLY = {
    "fetch_all_orders", "fetch_order_status", "fetch_order_by_transaction_id", "fetch_settlements_by_date",
    "fetch_settlement_orders", "fetch_refund_list", "fetch_refund_status", "fetch_payment_links",
    "fetch_transactions_by_link_id", "fetch_subscription_status", "validate_vpa",
}


def _server():
    if config.PAYTM_MCP_URL in ("", "internal"):
        from ..paytm_mcp import mcp  # in-process
        return mcp
    return config.PAYTM_MCP_URL


def _schema_without_mid(schema: dict) -> dict:
    props = {k: v for k, v in (schema.get("properties") or {}).items() if k != "mid"}
    return {**schema, "properties": props, "required": [r for r in schema.get("required", []) if r != "mid"]}


def _result(res) -> dict | str:
    if res.structured_content:
        return res.structured_content
    text = "".join(getattr(c, "text", "") for c in res.content)
    try:
        return json.loads(text)
    except ValueError:
        return text


@asynccontextmanager
async def paytm_tools(mid: str, allow: set[str] = READ_ONLY) -> AsyncIterator[list[BaseTool]]:
    """`async with paytm_tools(mid) as tools:` — the session stays open while the agent runs."""
    async with Client(_server()) as client:
        listed = (await client.list_tools()).tools

        def bind(name: str):
            async def run(**args) -> dict | str:
                res = await client.call_tool(name, {**{k: v for k, v in args.items() if v is not None}, "mid": mid})
                return {"error": _result(res)} if res.is_error else _result(res)
            return run

        yield [StructuredTool(name=t.name, description=t.description or t.name,
                              args_schema=_schema_without_mid(t.input_schema), coroutine=bind(t.name))
               for t in listed if t.name in allow]
