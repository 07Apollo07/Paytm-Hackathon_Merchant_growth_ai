"""Saakh API routes, mounted at /api. Models in models.py are the contract.

Transactions: Paytm calls (paytm_client) are never awaited while this request holds a write
transaction, because the Paytm mock writes to the same SQLite file.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from html import escape

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse

from .. import clock, config, paytm_client as paytm
from ..db import all_, insert, one, scalar, tx, update
from . import engines as eng
from . import models as M
from .core import (ALIASES, add_months, d, env, event, js_weekday, money, next_festival, process_payment_events,
                   shop_by_id, shop_header, shop_of)

router = APIRouter()
E = M.Envelope


def today() -> date:
    return clock.today()


# ====================================================================== shared builders

def eligibility_model(el: dict) -> M.Eligible | M.NotEligibleYet:
    if el["matched"]:
        nxt = el["nudge"]["target"] if el["nudge"] else None
        return M.Eligible(upTo=money(el["upTo"]), lendersChecked=el["lendersChecked"],
                          offersMatched=len(el["matched"]), nextLevel=money(nxt),
                          meterPct=round(el["upTo"] / nxt * 100) if nxt else 100)
    if el["needMonths"]:
        return M.NotEligibleYet(reason=M.HistoryMonthsReason(have=el["months"], need=el["needMonths"]),
                                checkAgainOn=add_months(el["paytmSince"], el["needMonths"]).isoformat())
    need = min(u["reason"]["need"] for u in el["unmatched"])
    return M.NotEligibleYet(reason=M.LowSalesReason(need=money(need)), checkAgainOn=None)


def nudge_model(el: dict) -> M.GrowNudge | None:
    n = el["nudge"]
    if not n:
        return None
    extra = -(-n["extra"] // 1000) * 1000  # round up to the next ₹10
    return M.GrowNudge(extraPerDay=money(extra), targetUpTo=money(n["target"]), weeks=eng.NUDGE_WEEKS,
                       progressPct=n["progressPct"])


def open_khata(c, shop_id: str) -> list[dict]:
    return all_(c, """SELECT k.*, k.amount_paise - COALESCE((SELECT SUM(p.amount_paise) FROM khata_payments p
                                                            WHERE p.khata_entry_id = k.id), 0) AS due_paise,
                             c.whatsapp_opt_in
                      FROM khata_entries k LEFT JOIN customers c ON c.id = k.customer_id
                      WHERE k.shop_id = :s AND k.status <> 'paid' ORDER BY k.created_at""", s=shop_id)


def brief(c, shop: dict, sales_days: dict, flow: list[dict], t: date) -> list:
    items: list = []
    yday = t - timedelta(days=1)
    if yday in sales_days:
        prev = [sales_days.get(yday - timedelta(weeks=w), (0, 0))[0] for w in range(1, 5)]
        prev = [p for p in prev if p]
        base = sum(prev) / len(prev) if prev else 0
        items.append(M.BriefSales(amount=money(sales_days[yday][0]),
                                  changePct=round((sales_days[yday][0] / base - 1) * 100) if base else 0,
                                  weekday=js_weekday(yday)))
    low = eng.lowest_stock_item(c, shop["shop_id"])
    if low:
        items.append(M.BriefLowStock(item=low["name"], qty=low["qty_on_hand"]))
    owed = [k for k in open_khata(c, shop["shop_id"]) if k["created_at"] < clock.ts()]
    if owed:
        items.append(M.BriefKhata(customers=len(owed), amount=money(sum(k["due_paise"] for k in owed))))
    fest = next_festival(t)
    if fest:
        items.append(M.BriefFestival(festival=fest[0], days=(fest[1] - t).days))
    soon = [x for x in eng.expiring(c, shop["shop_id"], t) if x["days"] <= 2]
    if soon and len(items) < 5:
        items.append(M.BriefExpiry(items=[x["row"]["name"] for x in soon], days=min(x["days"] for x in soon),
                                   discountPct=max(x["discount"] for x in soon)))
    if any(f["tight"] for f in flow) and len(items) < 5:
        items.append(M.BriefTightWeek())
    return items


def pending_bills(c, shop_id: str) -> list[dict]:
    return all_(c, """SELECT b.*, x.name AS distributor FROM purchase_bills b
                      LEFT JOIN distributors x ON x.id = b.distributor_id
                      WHERE b.shop_id = :s AND b.status = 'pending_review' ORDER BY b.bill_date""", s=shop_id)


def current_draft(c, shop_id: str) -> list[dict]:
    head = one(c, "SELECT batch_id FROM reorder_drafts WHERE shop_id = :s ORDER BY created_at DESC LIMIT 1",
               s=shop_id)
    if not head:
        return []
    return all_(c, """SELECT r.*, s.name, s.unit, s.pack_size, s.unit_cost_paise, x.name AS distributor
                      FROM reorder_drafts r JOIN stock_items s ON s.id = r.stock_item_id
                      LEFT JOIN distributors x ON x.id = r.distributor_id
                      WHERE r.batch_id = :b ORDER BY r.suggested_qty * s.unit_cost_paise DESC""", b=head["batch_id"])


def forecast_card(flow: list[dict]) -> M.ForecastCard:
    tight = any(f["tight"] for f in flow)
    rent, bill = any(f["rent"] for f in flow), any(f["dist"] for f in flow)
    reason = ("rent_and_bill" if rent and bill else "rent" if rent else "bill" if bill else None) if tight else None
    return M.ForecastCard(tightWeek=tight, reason=reason)


# ====================================================================== merchants

@router.get("/merchants", response_model=E[list[M.MerchantSummary]], tags=["Saakh"])
def merchants():
    """Demo merchants. Sunita and Raju also answer to the aliases `sunita` and `raju`."""
    alias_of = {v: k for k, v in ALIASES.items() if k != "demo"}
    with tx() as c:
        rows = all_(c, """SELECT m.id, m.name, m.segment, m.language, s.name AS shop, s.device_type, s.area
                          FROM merchants m JOIN shops s ON s.merchant_id = m.id
                          ORDER BY CASE m.name WHEN 'Sunita Patil' THEN 0 WHEN 'Raju Sabziwala' THEN 1 ELSE 2 END,
                                   s.name""")
    return env([M.MerchantSummary(merchantId=r["id"], alias=alias_of.get(r["name"]), merchantName=r["name"],
                                  shopName=r["shop"], segment=r["segment"], deviceType=r["device_type"],
                                  area=r["area"], language=r["language"]) for r in rows])


# ====================================================================== home

@router.get("/merchants/{merchant_id}/home", response_model=E[M.HomeView], tags=["Saakh"])
async def home(merchant_id: str):
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
    sales_days = await eng.paytm_daily(shop["paytm_mid"], t - timedelta(days=29), t - timedelta(days=1))
    with tx() as c:
        el = await eng.eligibility(c, shop, t)
    with tx() as c:
        process_payment_events(c)
        eng.ensure_festival_draft(c, shop, t)
        flow = eng.cash_flow(c, shop["shop_id"], t)
        alerts = all_(c, "SELECT * FROM fake_payment_alerts WHERE shop_id = :s AND acknowledged_at IS NULL "
                         "ORDER BY alert_time DESC", s=shop["shop_id"])
        bills = pending_bills(c, shop["shop_id"])
        owed = open_khata(c, shop["shop_id"])
        draft = current_draft(c, shop["shop_id"])
        view = M.HomeView(
            shop=shop_header(c, shop),
            fakePaymentAlerts=[M.FakePaymentAlert(id=a["id"], amount=money(a["amount_paise"]), claimedAt=a["claimed_at"],
                                                  alertTime=a["alert_time"], paytmOrderId=a["paytm_order_id"])
                               for a in alerts],
            brief=brief(c, shop, sales_days, flow, t),
            cards=M.HomeCards(
                billToReview=M.BillToReviewCard(
                    billId=bills[0]["id"], distributor=bills[0]["distributor"] or "Distributor",
                    flag="price_rise" if bills[0]["price_rise_flag"] else
                    "missed_scheme" if bills[0]["missed_scheme_flag"] else None) if bills else None,
                khata=M.KhataCard(totalOwed=money(sum(k["due_paise"] for k in owed)), customers=len(owed)),
                reorder=M.ReorderCard(draftId=draft[0]["batch_id"], distributor=draft[0]["distributor"],
                                      festival=draft[0]["festival"])
                if draft and draft[0]["status"] == "pending" else None,
                forecast=forecast_card(flow)),
            loan=eligibility_model(el))
    return env(view)


# ====================================================================== stock & purchase bills

@router.get("/merchants/{merchant_id}/stock", response_model=E[M.StockView], tags=["Saakh"])
def stock(merchant_id: str):
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
        arriving = eng.pending_bill_qty(c, shop["shop_id"])
        recent_bill = one(c, """SELECT id FROM purchase_bills WHERE shop_id = :s AND status = 'confirmed'
                                AND reviewed_at >= :since ORDER BY reviewed_at DESC LIMIT 1""",
                          s=shop["shop_id"], since=clock.ts(clock.now() - timedelta(minutes=15)))
        changed = {r["stock_item_id"] for r in all_(c, "SELECT stock_item_id FROM stock_movements WHERE ref_id = :b",
                                                    b=recent_bill["id"])} if recent_bill else set()
        items = [M.StockItem(id=s["id"], name=s["name"], category=s["category"], unit=s["unit"],
                             qtyOnHand=s["qty_on_hand"], reorderLevel=s["reorder_level"],
                             lowStock=s["qty_on_hand"] < s["reorder_level"], arrivingQty=arriving.get(s["id"], 0),
                             expiresInDays=eng.days_to(s["expiry_date"], t), changed=s["id"] in changed,
                             barcode=s["gs1_barcode"])
                 for s in eng.stock_rows(c, shop["shop_id"])]
        items.sort(key=lambda i: (not i.lowStock, i.name))
        view = M.StockView(
            items=items,
            expiring=[M.ExpiringItem(stockItemId=x["row"]["id"], name=x["row"]["name"], qtyOnHand=x["row"]["qty_on_hand"],
                                     expiresInDays=x["days"], suggestedDiscountPct=x["discount"],
                                     repeatCustomersOptedIn=x["optedIn"]) for x in eng.expiring(c, shop["shop_id"], t)],
            billsToReview=[M.BillToReview(billId=b["id"], distributor=b["distributor"] or "Distributor",
                                          billDate=b["bill_date"]) for b in pending_bills(c, shop["shop_id"])])
    return env(view)


def _bill_view(c, bill_id: str) -> M.BillReviewView:
    b = one(c, """SELECT b.*, x.name AS distributor FROM purchase_bills b
                  LEFT JOIN distributors x ON x.id = b.distributor_id WHERE b.id = :b""", b=bill_id)
    if not b:
        raise HTTPException(404, "bill not found")
    lines = all_(c, """SELECT i.*, s.name AS item_name, s.unit FROM purchase_bill_items i
                       LEFT JOIN stock_items s ON s.id = i.stock_item_id WHERE i.purchase_bill_id = :b
                       ORDER BY i.rowid""", b=bill_id)
    flags: list = []
    for ln in lines:
        if ln["stock_item_id"]:
            prev = one(c, """SELECT i.rate_paise FROM purchase_bill_items i JOIN purchase_bills p
                             ON p.id = i.purchase_bill_id WHERE i.stock_item_id = :s AND p.status = 'confirmed'
                             AND p.id <> :b AND p.bill_date <= :d ORDER BY p.bill_date DESC, p.created_at DESC
                             LIMIT 1""", s=ln["stock_item_id"], b=bill_id, d=b["bill_date"])
            if prev and ln["rate_paise"] > prev["rate_paise"]:
                flags.append(M.PriceRiseFlag(item=ln["item_name"] or ln["raw_name"],
                                             deltaPerUnit=money(ln["rate_paise"] - prev["rate_paise"]),
                                             previousUnitCost=money(prev["rate_paise"]), unit=ln["unit"] or "unit"))
        if ln["scheme_text"] and "+" in ln["scheme_text"]:
            buy, free = (int(x) for x in ln["scheme_text"].split("+"))
            missing = ln["qty"] // buy * free - ln["free_qty"]
            if missing > 0:
                flags.append(M.MissedSchemeFlag(item=ln["item_name"] or ln["raw_name"],
                                                scheme=f"{buy} + {free}", missingQty=missing))
    return M.BillReviewView(
        billId=b["id"], distributor=b["distributor"] or "Distributor", billNo=b["bill_no"], billDate=b["bill_date"],
        total=money(b["total_paise"]), photoUrl=None, reviewed=b["status"] != "pending_review", flags=flags,
        lines=[M.BillLine(id=ln["id"], name=ln["item_name"] or ln["raw_name"], qty=ln["qty"], freeQty=ln["free_qty"],
                          unitCost=money(ln["rate_paise"]), lineTotal=money(ln["line_total_paise"]),
                          unclear=bool(ln["unclear"]), unclearReason=ln["unclear_reason"]) for ln in lines])


@router.get("/purchase-bills/{bill_id}", response_model=E[M.BillReviewView], tags=["Saakh"])
def purchase_bill(bill_id: str):
    with tx() as c:
        return env(_bill_view(c, bill_id))


@router.post("/purchase-bills/{bill_id}/confirm", response_model=E[M.Ok], tags=["Saakh"])
def confirm_bill(bill_id: str, body: M.ConfirmBillBody):
    """The merchant checked the lines (correcting quantities if needed). Stock goes up only now."""
    with tx() as c:
        b = one(c, "SELECT * FROM purchase_bills WHERE id = :b", b=bill_id)
        if not b:
            raise HTTPException(404, "bill not found")
        if b["status"] != "pending_review":
            raise HTTPException(409, "bill already reviewed")
        now = clock.ts()
        total = 0
        for ln in all_(c, "SELECT * FROM purchase_bill_items WHERE purchase_bill_id = :b", b=bill_id):
            qty = body.lines.get(ln["id"], ln["qty"])
            if qty < 0 or qty > 10000:
                raise HTTPException(422, "invalid quantity")
            update(c, "purchase_bill_items", {"id": ln["id"]},
                   {"qty": qty, "line_total_paise": qty * ln["rate_paise"], "unclear": 0})
            total += qty * ln["rate_paise"]
            if ln["stock_item_id"] and qty + ln["free_qty"] > 0:
                insert(c, "stock_movements", {"stock_item_id": ln["stock_item_id"], "type": "IN",
                                              "ref_type": "purchase_bill", "ref_id": bill_id,
                                              "qty": qty + ln["free_qty"], "cost_at_movement_paise": ln["rate_paise"],
                                              "created_at": now})
                s = one(c, "SELECT * FROM stock_items WHERE id = :i", i=ln["stock_item_id"])
                update(c, "stock_items", {"id": s["id"]}, {
                    "qty_on_hand": s["qty_on_hand"] + qty + ln["free_qty"], "unit_cost_paise": ln["rate_paise"],
                    "price_rise_flag": int(ln["rate_paise"] > (s["unit_cost_paise"] or 0)),
                    "missed_scheme_flag": b["missed_scheme_flag"], "batch_no": f"{s['sku']}-{today():%y%m%d}",
                    "expiry_date": (today() + timedelta(days=s["shelf_life_days"] or 365)).isoformat(),
                    "updated_at": now})
        update(c, "purchase_bills", {"id": bill_id}, {"status": "confirmed", "reviewed_at": now, "total_paise": total})
    return env(M.Ok(id=bill_id))


@router.post("/stock-items/{item_id}/expiry-offer", response_model=E[M.Ok], tags=["Saakh"])
def expiry_offer(item_id: str):
    """Merchant approved telling opted-in repeat customers about the expiry discount (WhatsApp, simulated)."""
    with tx() as c:
        s = one(c, "SELECT * FROM stock_items WHERE id = :i", i=item_id)
        if not s:
            raise HTTPException(404, "stock item not found")
        x = next((x for x in eng.expiring(c, s["shop_id"], today()) if x["row"]["id"] == item_id), None)
        if not x:
            raise HTTPException(409, "item is not close to expiry, or the offer was already sent")
        event(c, s["shop_id"], "whatsapp", "expiry_offer_sent",
              {"stockItemId": item_id, "expiryDate": s["expiry_date"], "discountPct": x["discount"],
               "customers": x["optedIn"]})
    return env(M.Ok(id=item_id))


# ====================================================================== checkout (barcode cart)

def priced_cart_model(p: dict) -> M.CartView:
    return M.CartView(
        lines=[M.PricedLine(barcode=x["barcode"], stockItemId=x["item"]["id"] if x["item"] else None,
                            name=x["item"]["name"] if x["item"] else None, unit=x["item"]["unit"] if x["item"] else None,
                            qty=x["qty"], unitPrice=money(x["unit_paise"]), lineTotal=money(x["total_paise"]),
                            qtyOnHand=x["item"]["qty_on_hand"] if x["item"] else None, warning=x["warning"])
               for x in p["lines"]],
        total=money(p["total_paise"]), unknownBarcodes=p["unknown"])


def sale_model(r: dict) -> M.SaleResult:
    return M.SaleResult(billId=r["bill_id"], total=money(r["total_paise"]), warnings=r["warnings"],
                        items=[M.SoldItem(stockItemId=i["id"], name=i["name"], qtyOnHand=i["qty_on_hand"],
                                          lowStock=i["low"]) for i in r["items"]])


@router.post("/merchants/{merchant_id}/cart/price", response_model=E[M.CartView], tags=["Saakh"])
def price_cart(merchant_id: str, body: M.CartPriceBody):
    """Scanned barcodes → priced lines and total (shelf price). Read only."""
    with tx() as c:
        shop = shop_of(c, merchant_id)
        return env(priced_cart_model(eng.price_cart(c, shop["shop_id"], [(x.barcode, x.qty) for x in body.lines])))


@router.post("/merchants/{merchant_id}/sales", response_model=E[M.SaleResult], tags=["Saakh"])
def record_sale(merchant_id: str, body: M.SaleBody):
    """Check out a cart: bill + stock out (+ khata). Saakh records how the customer paid; it moves no money.
    409 = this cartId was already checked out; 422 = unknown item, or khata without a customer."""
    try:
        with tx() as c:
            shop = shop_of(c, merchant_id)
            r = eng.record_sale(c, shop, body.cartId, [(x.stockItemId, x.qty) for x in body.lines],
                                body.paymentMode, body.customerId, body.source)
    except eng.SaleError as err:
        raise HTTPException(err.status, str(err))
    return env(sale_model(r))


@router.get("/merchants/{merchant_id}/customers", response_model=E[list[M.CustomerSummary]], tags=["Saakh"])
def customers(merchant_id: str):
    with tx() as c:
        shop = shop_of(c, merchant_id)
        rows = all_(c, "SELECT id, name, whatsapp_opt_in FROM customers WHERE shop_id = :s ORDER BY name",
                    s=shop["shop_id"])
    return env([M.CustomerSummary(id=r["id"], name=r["name"], optedIn=bool(r["whatsapp_opt_in"])) for r in rows])


# ====================================================================== khata

async def _ensure_reminder_link(entry: dict, shop: dict) -> str:
    if entry["paytm_link_url"]:
        return entry["paytm_link_url"]
    link = await paytm.link_create(shop["paytm_mid"], entry["due_paise"] / 100, entry["customer_name"],
                                   f"Khata dues at {shop['shop_name']}", entry["customer_phone"])
    with tx() as c:
        update(c, "khata_entries", {"id": entry["id"]}, {"paytm_link_url": link["shortUrl"]})
    return link["shortUrl"]


def _khata_customers(c, shop_id: str, t: date) -> list[M.KhataCustomer]:
    out = []
    for k in open_khata(c, shop_id):
        sent = d(k["reminder_sent_at"]) if k["reminder_sent_at"] else None
        nxt = sent + timedelta(days=7) if sent else None
        out.append(M.KhataCustomer(entryId=k["id"], customerId=k["customer_id"], name=k["customer_name"],
                                   amount=money(k["due_paise"]), daysOwed=(t - d(k["created_at"])).days,
                                   optedIn=bool(k["whatsapp_opt_in"]),
                                   nextReminderAllowedOn=nxt.isoformat() if nxt and nxt > t else None))
    return sorted(out, key=lambda x: -x.daysOwed)


@router.get("/merchants/{merchant_id}/khata", response_model=E[M.KhataView], tags=["Saakh"])
async def khata(merchant_id: str):
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
        process_payment_events(c)
        customers = _khata_customers(c, shop["shop_id"], t)
        entries = {k["id"]: k for k in open_khata(c, shop["shop_id"])}
    draft_for = next((x for x in customers if x.optedIn and not x.nextReminderAllowedOn and x.daysOwed >= 7), None)
    link = await _ensure_reminder_link(entries[draft_for.entryId], shop) if draft_for else None
    with tx() as c:
        month_start = t.replace(day=1).isoformat()
        recovered = scalar(c, """SELECT COALESCE(SUM(p.amount_paise),0) FROM khata_payments p
                                 JOIN khata_entries k ON k.id = p.khata_entry_id
                                 WHERE k.shop_id = :s AND p.paid_at >= :m""", s=shop["shop_id"], m=month_start)
        heard = one(c, """SELECT * FROM khata_entries WHERE shop_id = :s AND source = 'voice'
                          AND substr(created_at,1,10) = :t ORDER BY created_at DESC LIMIT 1""",
                    s=shop["shop_id"], t=t.isoformat())
        view = M.KhataView(
            totalOwed=money(sum(e["due_paise"] for e in entries.values())), recoveredThisMonth=money(recovered),
            customers=customers,
            lastHeard=M.LastHeard(transcript=f"{heard['customer_name'].split()[0]}, ₹{heard['amount_paise'] // 100} udhaar",
                                  customerName=heard["customer_name"], amount=money(heard["amount_paise"]),
                                  confirmationSent=bool(heard["whatsapp_sent_at"])) if heard else None,
            reminderDraft=M.ReminderDraft(entryId=draft_for.entryId, customerName=draft_for.name,
                                          amount=draft_for.amount, shopName=shop["shop_name"],
                                          paymentLinkUrl=link) if draft_for else None)
    return env(view)


@router.post("/merchants/{merchant_id}/khata/entries", response_model=E[M.Ok], tags=["Saakh"])
def add_khata_entry(merchant_id: str, body: M.KhataEntryBody):
    """Record udhaar by voice or tap. Opted-in customers get a WhatsApp confirmation (simulated)."""
    with tx() as c:
        shop = shop_of(c, merchant_id)
        name = body.customerName.strip()
        cust = one(c, """SELECT * FROM customers WHERE shop_id = :s AND (lower(name) = lower(:n)
                         OR lower(name) LIKE lower(:p)) ORDER BY lower(name) = lower(:n) DESC LIMIT 1""",
                   s=shop["shop_id"], n=name, p=f"{name} %")
        now = clock.ts()
        e = insert(c, "khata_entries", {
            "shop_id": shop["shop_id"], "customer_id": cust["id"] if cust else None, "bill_id": None,
            "customer_name": cust["name"] if cust else name, "customer_phone": cust["phone"] if cust else None,
            "amount_paise": body.amount * 100, "status": "owed", "source": body.source,
            "due_date": (today() + timedelta(days=7)).isoformat(), "reminder_sent_at": None, "paytm_link_url": None,
            "whatsapp_sent_at": now if cust and cust["whatsapp_opt_in"] else None, "created_at": now})
        if e["whatsapp_sent_at"]:
            event(c, shop["shop_id"], "whatsapp", "khata_confirmation_sent",
                  {"entryId": e["id"], "customerId": cust["id"], "amount_paise": e["amount_paise"]})
    return env(M.Ok(id=e["id"]))


@router.post("/khata-entries/{entry_id}/reminders", response_model=E[M.Ok], tags=["Saakh"])
async def send_reminder(entry_id: str):
    """Merchant tapped Send. Opted-in customers only, at most one reminder a week, with a Paytm link."""
    t = today()
    with tx() as c:
        k = next((x for x in all_(c, "SELECT shop_id FROM khata_entries WHERE id = :e", e=entry_id)), None)
        if not k:
            raise HTTPException(404, "khata entry not found")
        shop = shop_by_id(c, k["shop_id"])
        entry = next((x for x in open_khata(c, k["shop_id"]) if x["id"] == entry_id), None)
        if not entry:
            raise HTTPException(409, "entry already paid")
        if not entry["whatsapp_opt_in"]:
            raise HTTPException(409, "customer has not opted in to WhatsApp")
        if entry["reminder_sent_at"] and d(entry["reminder_sent_at"]) + timedelta(days=7) > t:
            raise HTTPException(409, "a reminder was sent less than a week ago")
    link = await _ensure_reminder_link(entry, shop)
    with tx() as c:
        update(c, "khata_entries", {"id": entry_id}, {"reminder_sent_at": clock.ts(), "whatsapp_sent_at": clock.ts()})
        event(c, k["shop_id"], "whatsapp", "khata_reminder_sent",
              {"entryId": entry_id, "amount_paise": entry["due_paise"], "paymentLinkUrl": link})
    return env(M.Ok(id=entry_id))


# ====================================================================== reorder

@router.get("/merchants/{merchant_id}/reorder-draft", response_model=E[M.ReorderView], tags=["Saakh"])
async def reorder_draft(merchant_id: str):
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
        eng.ensure_festival_draft(c, shop, t)
        rows = current_draft(c, shop["shop_id"])
    if not rows:
        raise HTTPException(404, "no reorder draft")
    vpa = rows[0]["distributor_vpa"]
    valid = bool(vpa) and (await paytm.validate_vpa(shop["paytm_mid"], vpa)).get("valid", False)
    fest = next_festival(t)
    lines = [M.ReorderLine(stockItemId=r["stock_item_id"], name=r["name"],
                           packSize=f"{r['pack_size']} {eng.plural(r['unit'], r['pack_size'])}",
                           packs=r["suggested_qty"] // r["pack_size"], units=r["suggested_qty"],
                           estCost=money(r["suggested_qty"] * r["unit_cost_paise"])) for r in rows]
    return env(M.ReorderView(
        draftId=rows[0]["batch_id"], festival=rows[0]["festival"],
        daysToFestival=(fest[1] - t).days if fest and rows[0]["festival"] == fest[0] else None,
        distributor=M.ReorderDistributor(name=rows[0]["distributor"], vpa=vpa, vpaValid=valid), lines=lines,
        estimatedTotal=money(sum(r["suggested_qty"] * r["unit_cost_paise"] for r in rows)),
        status="sent" if rows[0]["status"] == "sent" else "pending"))


@router.post("/reorder-drafts/{draft_id}/send", response_model=E[M.Ok], tags=["Saakh"])
def send_reorder(draft_id: str):
    """Merchant reviewed the draft and tapped Send to distributor (WhatsApp, simulated). No payment is made."""
    with tx() as c:
        rows = all_(c, "SELECT * FROM reorder_drafts WHERE batch_id = :b", b=draft_id)
        if not rows:
            raise HTTPException(404, "draft not found")
        if rows[0]["status"] == "sent":
            raise HTTPException(409, "draft already sent")
        now = clock.ts()
        update(c, "reorder_drafts", {"batch_id": draft_id},
               {"status": "sent", "approved_by": "merchant", "sent_at": now})
        event(c, rows[0]["shop_id"], "whatsapp", "reorder_sent", {"draftId": draft_id, "lines": len(rows)})
    return env(M.Ok(id=draft_id))


# ====================================================================== money & offers

def _reasons(c, shop: dict, el: dict, t: date) -> list[M.LimitReason]:
    out = [M.LimitReason(kind="steady_daily_sales", strength="strong", value=el["daysWithSales"]),
           M.LimitReason(kind="months_on_paytm", strength="strong", value=el["months"])]
    for kind, val in (("digital_share", eng.digital_share_pct(c, shop["shop_id"], t)),
                      ("khata_recovery", eng.khata_recovery_pct(c, shop["shop_id"], t)),
                      ("bill_regularity", eng.bills_on_time_pct(c, shop["shop_id"], t))):
        if val is not None:
            out.append(M.LimitReason(kind=kind, strength="estimate", value=val))
    return out[:3]


def _credit_health(c, shop: dict, el: dict, t: date) -> M.CreditHealth:
    improve = []
    on_time = eng.bills_on_time_pct(c, shop["shop_id"], t)
    if on_time is not None and on_time < 95:
        improve.append("pay_bills_on_time")
    share = eng.digital_share_pct(c, shop["shop_id"], t)
    if share is None or share < 80:
        improve.append("more_qr_payments")
    if any(k["created_at"] < (t - timedelta(days=7)).isoformat() for k in open_khata(c, shop["shop_id"])):
        improve.append("recover_khata")
    if shop["device_type"] == "soundbox" and scalar(c, "SELECT COUNT(*) FROM device_health WHERE shop_id = :s "
                                                       "AND status <> 'ok'", s=shop["shop_id"]):
        improve.append("keep_soundbox_on")
    standing = "good" if el["matched"] and len(improve) <= 2 else "fair" if el["matched"] else "building"
    return M.CreditHealth(standing=standing, improvements=improve[:3])


@router.get("/merchants/{merchant_id}/money", response_model=E[M.MoneyView], tags=["Saakh"])
async def money_view(merchant_id: str):
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
        el = await eng.eligibility(c, shop, t)
        flow = eng.cash_flow(c, shop["shop_id"], t)
        p = eng.pnl(c, shop["shop_id"], t)
        view = M.MoneyView(
            cashFlow=[M.CashFlowDay(date=f["date"].isoformat(), expectedSales=money(f["expected"]),
                                    knownBills=money(f["known"]), net=money(f["net"]), tight=f["tight"],
                                    note=f["note"]) for f in flow],
            pnl=M.Pnl(fromDate=p["from"].isoformat(), toDate=p["to"].isoformat(), revenueIn=money(p["revenue"]),
                      costOut=money(p["costOut"]), stockValue=money(p["stockValue"]),
                      cashSalesIncluded=money(p["cash"]),
                      categories=[M.PnlCategory(category=x["category"], revenue=money(x["revenue"]),
                                                marginPct=x["marginPct"]) for x in p["categories"]]),
            eligibility=eligibility_model(el), reasons=_reasons(c, shop, el, t), nudge=nudge_model(el),
            creditHealth=_credit_health(c, shop, el, t))
    return env(view)


@router.post("/merchants/{merchant_id}/cash-sales", response_model=E[M.Ok], tags=["Saakh"])
def cash_sales(merchant_id: str, body: M.CashSalesBody):
    """Cash sales for the current P&L period (last 30 days). Replaces any earlier figure for the period."""
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
        e = insert(c, "cash_sales_entries", {"shop_id": shop["shop_id"], "amount_paise": body.amount * 100,
                                             "period_from": (t - timedelta(days=30)).isoformat(),
                                             "period_to": (t - timedelta(days=1)).isoformat(), "created_at": clock.ts()})
    return env(M.Ok(id=e["id"]))


@router.get("/merchants/{merchant_id}/offers", response_model=E[M.OffersView], tags=["Saakh"])
async def offers(merchant_id: str):
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
        el = await eng.eligibility(c, shop, t)
    with tx() as c:
        rows = eng.sync_offers(c, shop["shop_id"], el)
    base = config.PUBLIC_BASE_URL
    matched = sorted((r for r in rows if r["status"] != "not_matched"), key=lambda r: (r["apr_pct"], r["lender_name"]))
    return env(M.OffersView(
        eligibility=eligibility_model(el),
        offers=[M.Offer(id=r["id"], lender=r["lender_name"], amount=money(r["amount_paise"]),
                        term=M.Term(value=r["term_days"], unit="days"), apr=f"{r['apr_pct']:.2f}",
                        repayment=M.Repayment(amount=money(r["repayment_obligation_paise"]), per="day"),
                        penalCharges=r["penal_charges"], kfsUrl=f"{base}/api/lenders/{r['lender_id']}/kfs",
                        handoffUrl=f"{base}/api/loan-offers/{r['id']}/journey", status=r["status"],
                        borrowingCheck=M.BorrowingCheck(flag=bool(r["borrowing_check_flag"]),
                                                        sharePctOfDailyIncome=r["sharePct"])) for r in matched],
        unmatched=[M.UnmatchedLender(lender=u["lender"]["name"],
                                     reason=M.MonthsOnPaytm(**u["reason"]) if u["reason"]["kind"] == "months_on_paytm"
                                     else M.MinDailySales(need=money(u["reason"]["need"])))
                   for u in sorted(el["unmatched"], key=lambda u: u["lender"]["name"])],
        nudge=nudge_model(el)))


@router.post("/loan-offers/{offer_id}/handoff", response_model=E[M.Ok], tags=["Saakh"])
def handoff(offer_id: str):
    """Records that the merchant chose to continue on the lender's own journey. Saakh books nothing."""
    with tx() as c:
        o = one(c, "SELECT * FROM loan_offers WHERE id = :o", o=offer_id)
        if not o:
            raise HTTPException(404, "offer not found")
        if o["status"] == "not_matched":
            raise HTTPException(409, "this lender did not match")
        update(c, "loan_offers", {"id": offer_id}, {"status": "handed_off"})
        event(c, o["shop_id"], "app", "offer_handed_off", {"offerId": offer_id, "lenderId": o["lender_id"]})
    return env(M.Ok(id=offer_id))


@router.post("/merchants/{merchant_id}/eligibility-alerts", response_model=E[M.Ok], tags=["Saakh"])
def eligibility_alerts(merchant_id: str):
    with tx() as c:
        shop = shop_of(c, merchant_id)
        event(c, shop["shop_id"], "app", "eligibility_alerts_on", {})
    return env(M.Ok())


@router.get("/lenders/{lender_id}/kfs", response_class=HTMLResponse, tags=["Saakh"])
def kfs(lender_id: str):
    """Key Fact Statement (demo placeholder written from the lender's stated terms)."""
    with tx() as c:
        l = one(c, "SELECT * FROM lenders WHERE id = :l", l=lender_id)
    if not l:
        raise HTTPException(404, "lender not found")
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Key Fact Statement · {escape(l['name'])}</title><body style="font-family:system-ui;max-width:560px;margin:24px auto;padding:0 16px">
<p style="color:#4A5B75">Demo document. A real KFS comes from the lending partner.</p>
<h1 style="color:#002E6E">Key Fact Statement · {escape(l['name'])}</h1>
<table cellpadding="6"><tr><td>Annual percentage rate</td><td>{l['apr_pct']:.2f}%</td></tr>
<tr><td>Term</td><td>{l['term_days']} days</td></tr><tr><td>Penal charges</td><td>{escape(l['penal_charges'])}</td></tr>
<tr><td>Cooling-off period</td><td>3 days</td></tr></table></body>""")


@router.get("/loan-offers/{offer_id}/journey", response_class=HTMLResponse, tags=["Saakh"])
def lender_journey(offer_id: str):
    """Stand-in for the lending partner's own journey (outside Saakh)."""
    with tx() as c:
        o = one(c, "SELECT o.*, l.name FROM loan_offers o JOIN lenders l ON l.id = o.lender_id WHERE o.id = :o",
                o=offer_id)
    if not o:
        raise HTTPException(404, "offer not found")
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{escape(o['name'])}</title><body style="font-family:system-ui;max-width:560px;margin:24px auto;padding:0 16px">
<p style="color:#4A5B75">Demo stand-in for {escape(o['name'])}'s own loan journey. Saakh is not part of it.</p>
<h1 style="color:#002E6E">{escape(o['name'])}</h1><p>Offer up to ₹{(o['amount_paise'] or 0) // 100:,}</p></body>""")


# ====================================================================== device, soundbox, whatsapp

@router.get("/merchants/{merchant_id}/device", response_model=E[M.DeviceView], tags=["Saakh"])
async def device(merchant_id: str):
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
        dv = one(c, "SELECT * FROM device_health WHERE shop_id = :s AND device_type IN ('soundbox','edc')",
                 s=shop["shop_id"])
        if not dv:
            raise HTTPException(404, "this shop has no Soundbox or EDC")
        last = one(c, "SELECT * FROM events WHERE shop_id = :s AND source = 'soundbox' AND type = 'payment_received' "
                      "ORDER BY occurred_at DESC LIMIT 1", s=shop["shop_id"])
        el = await eng.eligibility(c, shop, t)
    month_start = t.replace(day=1)
    daily = await eng.paytm_daily(shop["paytm_mid"], month_start, t - timedelta(days=1)) if t.day > 1 else {}
    steps = []
    if (dv["battery_level"] or 100) < 30 or dv["status"] == "silent":
        steps.append("charge")
    if (dv["volume_level"] or 100) < 50:
        steps.append("volume_up")
    if dv["network_status"] in ("weak", "offline"):
        steps.append("move_near_window")
    if dv["status"] != "ok":
        steps.append("restart")
    # What eligibility would be without the Soundbox-era growth: same rules at 80% of today's average.
    effect = None
    if el["matched"]:
        lower = max((t_["max_amount_paise"] for m in el["matched"]
                     for t_ in json.loads(m["lender"]["criteria"])["tiers"]
                     if el["avgDaily"] * 0.8 >= t_["min_avg_daily_paise"]), default=0)
        effect = el["upTo"] - lower or None
    payload = json.loads(last["payload"]) if last else None
    return env(M.DeviceView(
        device=M.Device(id=dv["id"], type=dv["device_type"],
                        state={"ok": "working", "attention": "needs_attention", "silent": "offline"}[dv["status"]],
                        batteryPct=dv["battery_level"],
                        network={"good": "good", "weak": "weak"}.get(dv["network_status"], "none"),
                        announcements="on" if dv["announcement_status"] == "on" else "silent",
                        volumePct=dv["volume_level"],
                        lastPaymentAnnounced=M.LastAnnounced(amount=money(payload["amount_paise"]),
                                                             at=last["occurred_at"]) if last else None,
                        ticketId=dv["ticket_id"]),
        fixSteps=steps,
        valueReport=M.ValueReport(month=f"{t:%Y-%m}", digitalSales=money(sum(v[0] for v in daily.values())),
                                  payments=sum(v[1] for v in daily.values()), deviceFee=money(dv["monthly_fee_paise"]),
                                  eligibilityEffect=money(effect))))


@router.get("/merchants/{merchant_id}/soundbox", response_model=E[M.SoundboxView], tags=["Saakh"])
async def soundbox(merchant_id: str):
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
    sales_days = await eng.paytm_daily(shop["paytm_mid"], t - timedelta(days=29), t - timedelta(days=1))
    with tx() as c:
        flow = eng.cash_flow(c, shop["shop_id"], t)
        evs = all_(c, """SELECT * FROM events WHERE shop_id = :s AND occurred_at <= :n AND (
                           (source = 'soundbox' AND type = 'payment_received') OR type = 'low_battery')
                         ORDER BY occurred_at DESC LIMIT 50""", s=shop["shop_id"], n=clock.ts())
        alerts = all_(c, "SELECT * FROM fake_payment_alerts WHERE shop_id = :s", s=shop["shop_id"])
        events = [M.SoundboxEvent(id=e["id"], type=e["type"],
                                  amount=money(json.loads(e["payload"]).get("amount_paise")), at=e["occurred_at"])
                  for e in evs]
        events += [M.SoundboxEvent(id=a["id"], type="fake_payment", amount=money(a["amount_paise"]), at=a["alert_time"])
                   for a in alerts]
        view = M.SoundboxView(shop=shop_header(c, shop), brief=brief(c, shop, sales_days, flow, t),
                              events=sorted(events, key=lambda e: e.at, reverse=True)[:50])
    return env(view)


@router.get("/merchants/{merchant_id}/whatsapp", response_model=E[M.WhatsAppView], tags=["Saakh"])
async def whatsapp(merchant_id: str):
    """Merchant ↔ Saakh WhatsApp thread. Replies are rule-based templates for now (agents come later)."""
    t = today()
    with tx() as c:
        shop = shop_of(c, merchant_id)
        el = await eng.eligibility(c, shop, t)
        evs = all_(c, "SELECT * FROM events WHERE shop_id = :s AND source = 'whatsapp' AND type = 'voice_question' "
                      "ORDER BY occurred_at", s=shop["shop_id"])
        alerts_on = bool(scalar(c, "SELECT 1 FROM events WHERE shop_id = :s AND type = 'eligibility_alerts_on'",
                                s=shop["shop_id"]))
    elig = eligibility_model(el)
    msgs: list = []
    first = shop["merchant_name"].split()[0]
    for i, e in enumerate(evs):
        p = json.loads(e["payload"])
        text = p.get("transcript_en", "")
        msgs.append(M.VoiceMessage(id=f"q{i}", sender="merchant", durationSec=max(2, len(text.split()) // 2),
                                   transcript=text))
        if isinstance(elig, M.NotEligibleYet) and elig.reason.kind == "history_months":
            reply = (f"Not eligible yet, {first} bhai. You have {elig.reason.have} months of Paytm history; "
                     f"our lending partners need at least {elig.reason.need} months.")
        elif isinstance(elig, M.Eligible):
            reply = f"You're eligible for up to ₹{int(float(elig.upTo)):,}. Open Saakh to see every offer."
        else:
            reply = "Not eligible yet. Steady daily payments on Paytm will help."
        msgs.append(M.VoiceMessage(id=f"a{i}", sender="saakh", durationSec=max(4, len(reply.split()) // 2),
                                   transcript=reply))
        msgs.append(M.EligibilityMessage(id=f"e{i}", eligibility=elig))
    return env(M.WhatsAppView(merchant=M.WhatsAppMerchant(
        name=shop["merchant_name"], kind={"qr": "QR merchant", "soundbox": "Soundbox merchant"}.get(
            shop["device_type"], "Paytm merchant"), area=shop["area"]),
        conversationLanguage=shop["language"], alertsOn=alerts_on, messages=msgs))


@router.post("/fake-payment-alerts/{alert_id}/acknowledge", response_model=E[M.Ok], tags=["Saakh"])
def acknowledge_fake_payment(alert_id: str):
    with tx() as c:
        if not update(c, "fake_payment_alerts", {"id": alert_id}, {"acknowledged_at": clock.ts()}):
            raise HTTPException(404, "alert not found")
    return env(M.Ok(id=alert_id))


# ====================================================================== console (Paytm's side)

SEGMENTS = [("entry_level", "Entry-level", "Static / mobile QR"), ("small", "Small retailers", "Soundbox"),
            ("mid_large", "Mid & large", "POS / EDC"), ("online", "Online", "Payment gateway"),
            ("omni", "Omni-channel", "Several")]


@router.get("/console", response_model=E[M.ConsoleView], tags=["Console"])
def console(days: int = Query(30, ge=1, le=180)):
    """Paytm's ops view across all merchants. Reads the Paytm mirror tables directly (it is Paytm's own console)."""
    t = today()
    since = (t - timedelta(days=days)).isoformat()
    with tx() as c:
        merchants = all_(c, """SELECT m.id, m.paytm_mid, m.segment, s.id AS shop_id, s.name, s.area
                               FROM merchants m JOIN shops s ON s.merchant_id = m.id""")
        totals = {r["paytm_mid"]: r["total"] for r in all_(c, """
            SELECT paytm_mid, SUM(total_amount_paise) AS total FROM backup_paytm_settlements
            WHERE settled_date > :a AND settled_date <= :t GROUP BY paytm_mid""", a=since, t=t.isoformat())}
        segs = []
        for key, name, device_label in SEGMENTS:
            ms = [m for m in merchants if m["segment"] == key]
            shares = [s for s in (eng.digital_share_pct(c, m["shop_id"], t, days) for m in ms) if s is not None]
            segs.append(M.ConsoleSegment(
                segment=key, name=name, device=device_label, merchants=len(ms),
                avgDailySales=money(sum(totals.get(m["paytm_mid"], 0) for m in ms) / days / max(1, len(ms))),
                digitalSharePct=round(sum(shares) / len(shares)) if shares else (100 if key == "online" else None),
                offersViewed=scalar(c, f"""SELECT COUNT(*) FROM loan_offers o JOIN shops s ON s.id = o.shop_id
                                           JOIN merchants m ON m.id = s.merchant_id WHERE m.segment = :g
                                           AND o.status IN ('viewing','handed_off')""", g=key)))
        recovered = scalar(c, "SELECT COALESCE(SUM(amount_paise),0) FROM khata_payments WHERE paid_at >= :a", a=since)
        bills = one(c, "SELECT COUNT(*) AS n, SUM(price_rise_flag OR missed_scheme_flag) AS f FROM purchase_bills "
                       "WHERE bill_date >= :a", a=since)
        silent_evs = all_(c, "SELECT DISTINCT shop_id FROM events WHERE type = 'device_silent' AND occurred_at >= :a",
                          a=since)
        silent_now = {r["shop_id"] for r in all_(c, "SELECT shop_id FROM device_health WHERE status = 'silent'")}
        revived = sum(1 for r in silent_evs if r["shop_id"] not in silent_now)
        handed = scalar(c, "SELECT COUNT(*) FROM loan_offers WHERE status = 'handed_off'")
        by_shop = {m["shop_id"]: m for m in merchants}
        cases: list[M.ConsoleCase] = []
        for e in all_(c, "SELECT * FROM events WHERE type = 'support_question' AND processed_at IS NULL"):
            m = by_shop[e["shop_id"]]
            cases.append(M.ConsoleCase(id=e["id"], shopName=m["name"], area=m["area"], kind="offer_question",
                                       detail={"question": json.loads(e["payload"]).get("text")},
                                       action="open_case", urgent=True))
        for dv in all_(c, "SELECT * FROM device_health WHERE status = 'silent' ORDER BY last_seen_at"):
            m = by_shop[dv["shop_id"]]
            hours = int((clock.now() - clock.parse_dt(dv["last_seen_at"])).total_seconds() // 3600)
            cases.append(M.ConsoleCase(id=dv["id"], shopName=m["name"], area=m["area"], kind="device_silent",
                                       detail={"hours": hours, "deviceType": dv["device_type"],
                                               "ticketId": dv["ticket_id"]},
                                       action="call_merchant", urgent=hours >= 72))
        for a in all_(c, "SELECT * FROM fake_payment_alerts WHERE alert_time >= :a ORDER BY alert_time DESC", a=since):
            m = by_shop[a["shop_id"]]
            cases.append(M.ConsoleCase(id=a["id"], shopName=m["name"], area=m["area"], kind="fake_payment",
                                       detail={"amount": money(a["amount_paise"]), "at": a["alert_time"]},
                                       action="open_case", urgent=False))
    return env(M.ConsoleView(
        periodDays=days,
        kpis=M.ConsoleKpis(merchantsWatched=len(merchants), segments=len(SEGMENTS), khataRecovered=money(recovered),
                           billAlertsPct=round((bills["f"] or 0) / bills["n"] * 100) if bills["n"] else 0,
                           devicesSilent=len(silent_now),
                           devicesRevivedPct=round(revived / len(silent_evs) * 100) if silent_evs else 0,
                           offersHandedOff=handed),
        segments=segs, cases=cases,
        safety=_safety(since)))


def _safety(since: str) -> M.ConsoleSafety:
    """AI-safety panel from the agent_run events app/agents writes. Evals (Langfuse) aren't wired: null."""
    with tx() as c:
        runs = [json.loads(r["payload"]) | {"id": r["id"]} for r in all_(
            c, "SELECT id, payload FROM events WHERE type = 'agent_run' AND occurred_at >= :a "
               "ORDER BY occurred_at DESC", a=since)]
    caught = [r for r in runs if r.get("reason") == "guardrail"]
    return M.ConsoleSafety(
        guardrailActions=len(caught),
        inventedNumbersCaught=sum(len(r.get("invented") or []) for r in runs),
        evalPassRatePct=None, mcpToolCalls=sum(r.get("toolCalls") or 0 for r in runs),
        events=[M.SafetyEvent(id=r["id"], outcome="rejected", text=f"{r['agent']}: " + "; ".join(
            [f"number not from code: {n:g}" for n in r.get("invented") or []] + list(r.get("banned") or [])))
            for r in caught[:5]])
