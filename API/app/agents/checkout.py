"""Checkout Agent (barcode cart): the merchant scanned a cart and said something like "Rahul, udhaar"
or "cash". The agent works out how the customer paid and who they are, and flags problems.

AI proposes, rules decide: the plan carries no lines (the sale is always exactly the scanned cart),
code checks the customer belongs to this shop, and the sale goes through the same step as the
Checkout button (engines.record_sale). If anything is unclear, nothing is recorded and the merchant
finishes with the button. Fallback (AI off/error): nothing recorded.
"""

from __future__ import annotations

from typing import Literal

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from ..db import all_, one, tx
from ..saakh import engines as eng
from ..saakh.core import money, shop_of
from .runtime import Run, language_name, react

AGENT = "checkout_agent"
BLOCKING = {"unknown_barcode", "customer_not_found", "payment_unclear"}


class CheckoutPlan(BaseModel):
    """How this cart is paid for. Lines are never part of the plan."""
    paymentMode: Literal["paytm_upi", "cash", "card", "other_upi", "khata"]
    customerId: str | None = Field(None, description="From find_customer; required for khata")
    warnings: list[Literal["unknown_barcode", "stock_below_zero", "low_stock_after_sale",
                           "customer_not_found", "payment_unclear"]] = []
    reply: str = Field(description="One or two short sentences for the merchant, in their language")


SYSTEM = """Task: check out the scanned cart at {shop} for {name}, in {lang}.
- The cart is in FACTS (already priced by Saakh). You cannot change items, quantities or prices.
- From the merchant's note decide paymentMode: Paytm/UPI scan → paytm_upi; cash; card; another UPI app →
  other_upi; udhaar/khata/"later"/"baad mein" → khata. No note or unclear → add payment_unclear and pick cash.
- For khata, call find_customer with the spoken name and use the id it returns. If no single match, add
  customer_not_found.
- Add unknown_barcode if any cart line has no stockItemId. Copy stock warnings from the cart lines.
- reply: say what you are recording (mode, customer, the cart total from FACTS), or what is blocking it."""


def _tools(shop_id: str, item_ids: list[str]) -> list[BaseTool]:
    async def lookup_barcode(barcode: str) -> dict:
        """Find the stock item for a barcode in this shop."""
        with tx() as c:
            r = one(c, "SELECT id, name, unit, qty_on_hand, selling_price_paise FROM stock_items "
                       "WHERE shop_id = :s AND gs1_barcode = :b", s=shop_id, b=barcode)
        return {"found": False} if not r else {"found": True, "stockItemId": r["id"], "name": r["name"],
                                                "unit": r["unit"], "qtyOnHand": r["qty_on_hand"],
                                                "price": money(r["selling_price_paise"])}

    async def stock_levels() -> list[dict]:
        """Stock on hand and reorder level for the items in this cart."""
        with tx() as c:
            rows = all_(c, "SELECT id, name, qty_on_hand, reorder_level FROM stock_items WHERE shop_id = :s",
                        s=shop_id)
        return [{"stockItemId": r["id"], "name": r["name"], "qtyOnHand": r["qty_on_hand"],
                 "reorderLevel": r["reorder_level"]} for r in rows if r["id"] in item_ids]

    async def find_customer(name: str) -> list[dict]:
        """Customers of this shop whose full name or first name matches (case-insensitive)."""
        n = name.strip().lower()
        with tx() as c:
            rows = all_(c, "SELECT id, name, whatsapp_opt_in FROM customers WHERE shop_id = :s", s=shop_id)
        hits = [r for r in rows if r["name"].lower() == n or r["name"].lower().split()[0] == n.split()[0]] if n else []
        return [{"customerId": r["id"], "name": r["name"], "whatsappOptIn": bool(r["whatsapp_opt_in"])}
                for r in hits[:5]]

    return [StructuredTool.from_function(coroutine=f) for f in (lookup_barcode, stock_levels, find_customer)]


async def checkout(merchant_id: str, cart_id: str, lines: list[tuple[str, int]], note: str | None,
                   language: str | None) -> tuple[Run, CheckoutPlan | None, dict | None, str]:
    """Returns (run, the plan as rules settled it, record_sale result or None, language)."""
    with tx() as c:
        shop = shop_of(c, merchant_id)
        priced = eng.price_cart(c, shop["shop_id"], lines)
    lang = language or shop["language"]
    cart = {"lines": [{"barcode": x["barcode"], "stockItemId": x["item"]["id"] if x["item"] else None,
                       "name": x["item"]["name"] if x["item"] else None, "qty": x["qty"],
                       "lineTotal": money(x["total_paise"]), "warning": x["warning"]} for x in priced["lines"]],
            "total": money(priced["total_paise"])}
    item_ids = [x["item"]["id"] for x in priced["lines"] if x["item"]]
    run = await react(AGENT, CheckoutPlan, shop_id=shop["shop_id"], text_field="reply",
                      system=SYSTEM.format(shop=shop["shop_name"], name=shop["merchant_name"].split()[0],
                                           lang=language_name(lang)),
                      question=f"Merchant's note: {note or '(none)'}", facts=[{"cart": cart}],
                      tools=_tools(shop["shop_id"], item_ids))
    plan: CheckoutPlan | None = run.data
    if plan is None:
        return run, None, None, lang

    # Rules settle the plan.
    warnings = set(plan.warnings)
    model_blocked = bool(warnings & BLOCKING)
    if priced["unknown"]:
        warnings.add("unknown_barcode")
    with tx() as c:
        cust_ok = bool(plan.customerId) and bool(one(c, "SELECT 1 AS x FROM customers WHERE id = :c AND shop_id = :s",
                                                     c=plan.customerId, s=shop["shop_id"]))
    customer_id = plan.customerId if cust_ok else None
    if (plan.customerId and not cust_ok) or (plan.paymentMode == "khata" and not customer_id):
        warnings.add("customer_not_found")
    sale = None
    if not warnings & BLOCKING:  # eng.SaleError (e.g. cart already checked out) goes back as the HTTP error
        with tx() as c:
            sale = eng.record_sale(c, shop, cart_id, [(x["item"]["id"], x["qty"]) for x in priced["lines"]],
                                   plan.paymentMode, customer_id, "agent")
        warnings.update(sale["warnings"])
    if sale is None and not model_blocked:
        run.text = None  # the model said it was done; rules stopped it, so its sentence would be wrong
    settled = plan.model_copy(update={"customerId": customer_id, "warnings": sorted(warnings)})
    return run, settled, sale, lang
