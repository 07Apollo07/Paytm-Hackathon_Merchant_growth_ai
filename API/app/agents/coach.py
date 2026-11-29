"""Saakh Money Coach — the first ReAct agent. Answers the merchant's own questions ("why is my limit
₹1,20,000?", "did yesterday's money settle?", "can I take this loan?", "who owes me?").

Tools (all read-only, bound to this merchant):
  - Paytm MCP (mcp_tools.py): orders, settlements, refunds, payment links, subscriptions, VPA checks
  - Saakh (tools.py): loan offers, P&L and cash flow, khata, stock alerts, device, reorder draft
It returns a CoachAnswer (structured output). Every number in `answer` must come from a tool result,
or the number guardrail replaces it with the rule-based reply the WhatsApp thread already uses.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..clock import today
from ..db import tx
from ..saakh import engines as eng
from ..saakh import models as M
from ..saakh import routes as R
from ..saakh.core import shop_of
from . import tools
from .mcp_tools import paytm_tools
from .runtime import Run, language_name, react

AGENT = "money_coach"


class CoachAnswer(BaseModel):
    """The structured answer. Only `answer` is shown to the merchant."""
    answer: str = Field(description="2-4 short sentences for the merchant, in their language. Numbers only "
                                    "from tool results.")
    topic: Literal["loan", "sales", "settlement", "refund", "khata", "stock", "device", "other"]
    screen: Literal["home", "money", "offers", "khata", "stock", "device"] | None = Field(
        None, description="The Saakh screen with the details, if one fits")


SYSTEM = """Task: answer {name}'s question about their shop {shop} ({area}), in {lang}, on {channel}.
Today is {today}. Paytm dates are YYYY-MM-DD; order and refund lists cover at most 30 days.
- Think about which tools hold the answer, call them, then answer from what they returned. Use Paytm
  tools for orders, payments, settlements and refunds; Saakh tools for loans, profit, khata, stock, device.
- Settlements arrive the day after the sale (T+1).
- 2 to 4 short sentences{voice}. If the tools don't have the answer, say so and point to the screen.
- Loans: mention every matching offer or none; compare by APR only (lowest first). Name lenders that
  didn't match and why. Repayment is a per-day obligation. If borrowingCheck.flag is true, say the daily
  repayment is a big share of daily income.
- If there is a draft (reorder, khata reminder, discount), say it's ready and the merchant decides."""


async def fallback_text(shop: dict) -> str:
    """Same rule-based reply the WhatsApp thread uses (English; the app shows localized cards)."""
    with tx() as c:
        el = await eng.eligibility(c, shop, today())
    elig = R.eligibility_model(el)
    first = shop["merchant_name"].split()[0]
    if isinstance(elig, M.NotEligibleYet) and elig.reason.kind == "history_months":
        return (f"Not eligible yet, {first}. You have {elig.reason.have} months of Paytm history; "
                f"our lending partners need at least {elig.reason.need} months.")
    if isinstance(elig, M.Eligible):
        return f"You're eligible for up to ₹{int(float(elig.upTo)):,}. Open Saakh to see every offer."
    return "Not eligible yet. Steady daily payments on Paytm will help."


async def ask(merchant_id: str, question: str, language: str | None = None,
              channel: str = "app") -> tuple[Run, str]:
    with tx() as c:
        shop = shop_of(c, merchant_id)
    lang = language or shop["language"]
    system = SYSTEM.format(name=shop["merchant_name"].split()[0], shop=shop["shop_name"], area=shop["area"],
                           lang=language_name(lang), channel=channel, today=today().isoformat(),
                           voice=", easy to listen to" if channel != "app" else "")
    async with paytm_tools(shop["paytm_mid"]) as paytm:
        run = await react(AGENT, CoachAnswer, shop_id=shop["shop_id"], system=system,
                          question=f"Merchant asks: {question}", tools=[*paytm, *tools.for_merchant(merchant_id)],
                          facts=[{"today": today().isoformat()}], fallback=await fallback_text(shop))
    return run, lang
