"""Read-only Saakh tools for agents. Each wraps an existing API view, so the numbers are the code's.

No tool here writes, sends or moves money. These same functions are what /mcp/saakh will expose to
LiteLLM's MCP gateway later; for now agents call them in-process.
"""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool

from ..saakh import routes as R


def _data(envelope: dict) -> dict:
    return envelope["data"].model_dump(mode="json")


async def loan_offers(merchant_id: str) -> dict[str, Any]:
    v = _data(await R.offers(merchant_id))
    return {"eligibility": v["eligibility"], "offers_sorted_by_lowest_apr": v["offers"],
            "lenders_not_matched": v["unmatched"], "how_to_reach_next_level": v["nudge"]}


async def money_overview(merchant_id: str) -> dict[str, Any]:
    v = _data(await R.money_view(merchant_id))
    return {"pnl_from_paytm_sales_and_bills": v["pnl"], "next_7_days_cash_flow": v["cashFlow"],
            "credit_health": v["creditHealth"], "what_sets_the_limit": v["reasons"]}


async def khata_summary(merchant_id: str) -> dict[str, Any]:
    v = _data(await R.khata(merchant_id))
    return {"total_owed": v["totalOwed"], "recovered_this_month": v["recoveredThisMonth"],
            "customers_oldest_first": v["customers"][:8], "reminder_ready_to_approve": v["reminderDraft"]}


async def stock_alerts(merchant_id: str) -> dict[str, Any]:
    v = _data(R.stock(merchant_id))
    return {"low_stock": [i for i in v["items"] if i["lowStock"]][:10], "expiring_soon": v["expiring"],
            "bills_to_review": v["billsToReview"]}


async def device_status(merchant_id: str) -> dict[str, Any]:
    try:
        v = _data(await R.device(merchant_id))
    except Exception:
        return {"device": None, "note": "this shop has no Soundbox or card machine"}
    return {"device": v["device"], "fix_steps_in_order": v["fixSteps"], "value_report": v["valueReport"]}


async def reorder_draft(merchant_id: str) -> dict[str, Any]:
    try:
        v = _data(await R.reorder_draft(merchant_id))
    except Exception:
        return {"draft": None}
    return {"draft": v, "note": "a draft only; it goes to the distributor after the merchant taps Send"}


_SPECS = [
    (loan_offers, "loan_offers", "Loan eligibility, every matching offer (lender, amount, term, APR, repayment, "
                                 "penal charges, KFS) sorted by lowest APR, lenders that did not match and why, "
                                 "and how to reach the next level."),
    (money_overview, "money_overview", "Profit and loss from Paytm sales and bills (last 30 days), the next "
                                       "7 days of cash flow with tight days, and credit health."),
    (khata_summary, "khata_summary", "Who owes the shop money (udhaar), how long, and any reminder draft."),
    (stock_alerts, "stock_alerts", "Low-stock items, items close to expiry with a suggested discount, and "
                                   "distributor bills waiting for review."),
    (device_status, "device_status", "Soundbox / card machine health, fix steps, and this month's value report."),
    (reorder_draft, "reorder_draft", "The current reorder draft for the distributor (festival stock), if any."),
]


def for_merchant(merchant_id: str, only: set[str] | None = None) -> list[BaseTool]:
    """Tools bound to one merchant, so the model can't read another shop's data."""
    def bind(fn):
        async def run() -> dict:  # no arguments: the merchant is fixed by the caller
            return await fn(merchant_id)
        return run

    return [StructuredTool.from_function(coroutine=bind(fn), name=name, description=desc)
            for fn, name, desc in _SPECS if not only or name in only]
