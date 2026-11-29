"""How every agent runs: code computes, the model phrases, guardrails check, a template catches failures.

    react()   ReAct agent (LangChain create_agent): the model calls read-only tools — Paytm MCP tools and
              Saakh tools — as many rounds as it needs, then returns a structured answer (a Pydantic schema).
    say()     one model call that phrases facts code already computed (no tools).
    extract() one structured-output call (parse a transcript, read a bill), checked by the caller's rules.

    tool results + merchant input ─► number + phrase guardrails ─► answer
                                     └─ AI off / timeout / error / guardrail ─► template

Each run writes one `events` row (source 'system', type 'agent_run'). The console's AI-safety panel
counts those rows, so its numbers are real.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from .. import config
from ..db import tx
from ..saakh.core import event
from . import guard, llm

log = logging.getLogger("saakh.agents")

MAX_STEPS = 12  # LangGraph recursion limit: about 5 tool rounds, then the structured answer
LANGUAGES = {"mr": "Marathi", "hi": "Hindi", "en": "English", "kn": "Kannada", "ta": "Tamil"}

HOUSE_RULES = """You are Saakh, a business partner for a small Indian shopkeeper who uses Paytm.
Rules you never break:
- Use ONLY numbers that appear in the facts or tool results you were given. Never calculate, estimate,
  add up or invent a number, amount, date or percentage. If a number is missing, say it without one.
- Write rupees as ₹ with Western digits (₹2,300), in every language.
- Saakh never moves money: never say you paid, sent, refunded or booked anything.
- Loans: you are neutral. Never call an offer best or recommended. Say "not eligible yet", never "rejected".
- Saakh suggests; the merchant decides. Offer drafts, never act on their behalf.
- Speak simply and warmly, like a helpful nephew in the shop. Short sentences. No markdown, no lists."""


@dataclass
class Run:
    """One agent run's outcome. `text` is None when the caller should use its template."""
    agent: str
    text: str | None
    source: str                      # "ai" | "template"
    reason: str | None = None        # fallback reason
    data: Any = None                 # structured output, when the agent asked for one
    invented: list[float] = field(default_factory=list)
    banned: list[str] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)


def language_name(code: str | None) -> str:
    return LANGUAGES.get((code or "en")[:2], "English")


def _log(shop_id: str | None, run: Run, model: str | None, ms: int):
    payload = {"agent": run.agent, "source": run.source, "reason": run.reason, "model": model,
               "latencyMs": ms, "toolCalls": len(run.tools_used), "tools": run.tools_used, "invented": run.invented, "banned": run.banned}
    try:
        with tx() as c:
            event(c, shop_id, "system", "agent_run", payload)
    except Exception:  # logging must never break a reply
        log.exception("could not log agent run")


async def say(agent: str, *, shop_id: str | None, system: str, user: str, facts: list,
              tier: str = "chat", fallback: str | None = None) -> Run:
    """Ask the model to phrase facts for the merchant. Guarded; falls back to `fallback` (None = client template)."""
    if not llm.enabled():
        return _done(shop_id, Run(agent, fallback, "template", "ai_off"), None, time.monotonic())
    started = time.monotonic()
    messages: list[BaseMessage] = [
        SystemMessage(f"{HOUSE_RULES}\n\n{system}"),
        HumanMessage(f"FACTS (from Saakh's code, the only numbers you may use):\n"
                     f"{json.dumps(facts, ensure_ascii=False, default=str)}\n\n{user}"),
    ]
    try:
        ai = await asyncio.wait_for(llm.chat_model(tier, agent=agent, shop_id=shop_id).ainvoke(messages),
                                    timeout=config.LLM_TIMEOUT_S)
        run = _checked(Run(agent, None, "ai"), _text(ai.content), [*facts, user], fallback)
    except asyncio.TimeoutError:
        run = Run(agent, fallback, "template", "timeout")
    except Exception as exc:  # network, provider: the demo must not break
        log.warning("agent %s failed: %s", agent, exc)
        run = Run(agent, fallback, "template", "error")
    return _done(shop_id, run, llm.model_name(tier), started)


async def react(agent: str, schema: type, *, shop_id: str | None, system: str, question: str,
                tools: Sequence[BaseTool], text_field: str = "answer", facts: Sequence = (),
                tier: str = "chat", fallback: str | None = None) -> Run:
    """ReAct agent with structured output. The guardrail accepts only numbers found in what the tools
    returned, the facts passed in, or the question. `run.data` is the schema instance on success."""
    if not llm.enabled():
        return _done(shop_id, Run(agent, fallback, "template", "ai_off"), None, time.monotonic())
    started = time.monotonic()
    graph = create_agent(llm.chat_model(tier, agent=agent, shop_id=shop_id), list(tools),
                         system_prompt=f"{HOUSE_RULES}\n\n{system}", response_format=ToolStrategy(schema))
    user = question if not facts else (f"FACTS: {json.dumps(list(facts), ensure_ascii=False, default=str)}\n\n"
                                       f"{question}")
    try:
        state = await asyncio.wait_for(graph.ainvoke({"messages": [HumanMessage(user)]},
                                                     {"recursion_limit": MAX_STEPS}),
                                       timeout=config.LLM_TIMEOUT_S * 2)
        names = {t.name for t in tools}
        results = [m for m in state["messages"] if isinstance(m, ToolMessage) and m.name in names]
        run = Run(agent, None, "ai", tools_used=[m.name for m in results])
        data = state.get("structured_response")
        if data is None:
            run.source, run.reason, run.text = "template", "unparsed", fallback
        else:
            run = _checked(run, getattr(data, text_field), [*facts, question, *(m.content for m in results)],
                           fallback)
            run.data = data if run.source == "ai" else None
    except asyncio.TimeoutError:
        run = Run(agent, fallback, "template", "timeout")
    except Exception as exc:  # network, provider, bad tool args, recursion limit
        log.warning("agent %s failed: %s", agent, exc)
        run = Run(agent, fallback, "template", "error")
    return _done(shop_id, run, llm.model_name(tier), started)


def _text(content) -> str:
    return (content if isinstance(content, str) else
            "".join(p.get("text", "") for p in content if isinstance(p, dict))).strip()


def _checked(run: Run, text: str | None, facts: list, fallback: str | None) -> Run:
    """Number + phrase guardrails. A reply that fails is replaced by the fallback."""
    text = (text or "").strip()
    run.invented = guard.invented_numbers(text, guard.allowed_numbers(*facts))
    run.banned = guard.banned_phrases(text)
    if not text:
        run.source, run.reason, run.text = "template", "unparsed", fallback
    elif run.invented or run.banned:
        run.source, run.reason, run.text = "template", "guardrail", fallback
    else:
        run.text = text
    return run


def _done(shop_id: str | None, run: Run, model: str | None, started: float) -> Run:
    _log(shop_id, run, model, int((time.monotonic() - started) * 1000))
    return run


async def extract(agent: str, schema: type, *, shop_id: str | None, system: str, content: str | list,
                  tier: str = "fast", validate: Callable[[Any], list[str]] | None = None) -> Run:
    """Structured output (parsing a transcript, reading a bill). `validate` is the rules check: it
    returns the problems it found, and any problem turns the run into a guardrail fallback."""
    if not llm.enabled():
        run = Run(agent, None, "template", "ai_off")
        _log(shop_id, run, None, 0)
        return run
    started = time.monotonic()
    try:
        model = llm.chat_model(tier, agent=agent, shop_id=shop_id, temperature=0)
        structured = model.with_structured_output(schema, method="function_calling")
        data = await asyncio.wait_for(
            structured.ainvoke([SystemMessage(system), HumanMessage(content=content)]),
            timeout=config.LLM_TIMEOUT_S * (2 if tier == "vision" else 1))
        problems = validate(data) if (validate and data is not None) else []
        if data is None:
            run = Run(agent, None, "template", "unparsed")
        elif problems:
            run = Run(agent, None, "template", "guardrail", banned=problems)
        else:
            run = Run(agent, None, "ai", data=data)
    except asyncio.TimeoutError:
        run = Run(agent, None, "template", "timeout")
    except Exception as exc:
        log.warning("agent %s failed: %s", agent, exc)
        run = Run(agent, None, "template", "error")
    _log(shop_id, run, llm.model_name(tier), int((time.monotonic() - started) * 1000))
    return run

