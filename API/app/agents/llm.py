"""The only way Saakh talks to a model: LangChain's ChatOpenAI pointed at the LiteLLM proxy.

LiteLLM owns provider keys, model routing, provider fallbacks, caching and Langfuse logging.
We pass `metadata` in the request body so LiteLLM tags each Langfuse trace with the agent and shop.
"""

from __future__ import annotations

import httpx
from langchain_openai import ChatOpenAI

from .. import config

TIERS = {"chat": lambda: config.LLM_MODEL, "fast": lambda: config.LLM_MODEL_FAST,
         "vision": lambda: config.LLM_MODEL_VISION}


def enabled() -> bool:
    return config.AI_ENABLED


def model_name(tier: str) -> str:
    return TIERS[tier]()


def chat_model(tier: str = "chat", *, agent: str, shop_id: str | None = None,
               temperature: float | None = None) -> ChatOpenAI:
    """A fresh client per run (cheap) so per-run metadata stays separate. Retries are LiteLLM's job."""
    return ChatOpenAI(
        model=model_name(tier),
        base_url=config.LLM_BASE_URL,
        api_key=config.LLM_API_KEY or "no-key",
        temperature=config.LLM_TEMPERATURE if temperature is None else temperature,
        timeout=config.LLM_TIMEOUT_S,
        max_retries=0,
        extra_body={"metadata": {"trace_name": f"saakh.{agent}", "tags": ["saakh", agent],
                                 "trace_user_id": shop_id or "ops", "generation_name": agent}},
    )


async def ping() -> bool:
    """Whether LiteLLM answers. Used by /api/ai/status only."""
    try:
        async with httpx.AsyncClient(timeout=3) as h:
            r = await h.get(f"{config.LLM_BASE_URL}/models",
                            headers={"Authorization": f"Bearer {config.LLM_API_KEY}"} if config.LLM_API_KEY else {})
        return r.status_code == 200
    except httpx.HTTPError:
        return False
