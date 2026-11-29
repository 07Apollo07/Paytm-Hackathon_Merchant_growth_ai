"""Paytm API paths, mounted under /paytm.

Real path on securestage/secure.paytmpayments.com  ->  here: /paytm + same path.
Paths marked (mock) don't exist on Paytm's public API docs.
"""

from __future__ import annotations

from datetime import timedelta
from html import escape

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from .. import clock, config
from ..db import tx
from . import service as svc
from .envelope import PaytmError, PaytmRequest, ok, page, require, to_paise

router = APIRouter()
EXPORT_DIR = config.DB_PATH.parent / "exports"


def _mid(req: PaytmRequest, mid_q: str | None) -> str:
    return req.body.get("mid") or mid_q or ""


# ======================================================================= Payments

@router.post("/theia/api/v1/initiateTransaction", tags=["Paytm · Payments"], summary="Initiate Transaction")
def initiate_transaction(req: PaytmRequest, mid: str | None = Query(None), orderId: str | None = Query(None)):
    """Creates a PENDING order and returns its txnToken. Body: mid, orderId, txnAmount{value,currency}, userInfo{custId}."""
    b = req.body
    order_id = b.get("orderId") or orderId
    require({"orderId": order_id, "txnAmount": b.get("txnAmount")}, "orderId", "txnAmount")
    with tx() as c:
        o = svc.initiate(c, _mid(req, mid), order_id, to_paise(b["txnAmount"], "txnAmount"),
                         (b.get("userInfo") or {}).get("custId"))
    return ok({"txnToken": o["txn_token"], "isPromoCodeValid": False, "authenticated": False})


@router.post("/theia/api/v1/processTransaction", tags=["Paytm · Payments"], summary="Process Transaction")
def process_transaction(req: PaytmRequest, mid: str | None = Query(None), orderId: str | None = Query(None)):
    """Pays a PENDING order. head.txnToken from Initiate. Body: paymentMode (UPI…), payerAccount (VPA).
    Mock: completes instantly; a payerAccount containing 'fail' makes it fail."""
    b = req.body
    m, order_id = _mid(req, mid), b.get("orderId") or orderId
    require({"orderId": order_id}, "orderId")
    with tx() as c:
        o = svc.pending_order(c, m, order_id, req.head.get("txnToken"))
        info = svc.complete(c, o, (b.get("paymentMode") or "UPI").upper(), b.get("payerAccount"))
    status = ("S", "0000", "Success") if info["STATUS"] == "TXN_SUCCESS" else ("F", info["RESPCODE"], info["RESPMSG"])
    return ok({"txnInfo": info, "callBackUrl": None}, *status)


@router.post("/v3/order/status", tags=["Paytm · Payments"], summary="Transaction Status (by orderId)")
def transaction_status(req: PaytmRequest):
    """Body: mid, orderId. Mock extension: pass txnId instead of orderId to look up by transaction."""
    b = req.body
    if not (b.get("orderId") or b.get("txnId")):
        raise PaytmError("F", "1001", "Request parameters are not valid: missing orderId")
    with tx() as c:
        body, status = svc.order_status(c, b.get("mid"), b.get("orderId"), b.get("txnId"))
    return ok(body, *status)


@router.post("/merchant-passbook/search/list/order/v2", tags=["Paytm · Payments"], summary="Order List")
def order_list(req: PaytmRequest):
    """Body: mid, fromDate, toDate (max 31 days), orderSearchStatus (SUCCESS/FAILED/PENDING/ALL),
    pageNumber, pageSize. Optional: orderId, txnId."""
    b = req.body
    num, size = page(b, "pageNumber", "pageSize")
    with tx() as c:
        body = svc.list_orders(c, b.get("mid"), clock.parse_dt(b.get("fromDate")),
                               clock.parse_dt(b.get("toDate"), end_of_day=True), b.get("orderSearchStatus"),
                               num, size, b.get("orderId"), b.get("txnId"))
    return ok(body)


@router.post("/merchant-passbook/search/list/order/v2/export", tags=["Paytm · Payments"],
             summary="Export orders to Excel (mock)")
def export_orders(req: PaytmRequest):
    """Body: mid, fromDate, toDate, orderSearchStatus. Returns fileUrl to an .xlsx file."""
    from openpyxl import Workbook

    b = req.body
    with tx() as c:
        data = svc.list_orders(c, b.get("mid"), clock.parse_dt(b.get("fromDate")),
                               clock.parse_dt(b.get("toDate"), end_of_day=True), b.get("orderSearchStatus"), 1, 100000)
    wb = Workbook()
    ws = wb.active
    ws.title = "Orders"
    cols = ["orderId", "txnId", "amount", "currency", "payMode", "orderStatus", "orderCreatedTime", "orderCompletedTime"]
    ws.append(cols)
    for o in data["orders"]:
        ws.append([o[k] for k in cols])
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    name = f"orders_{b.get('mid')}_{clock.now():%Y%m%d%H%M%S}.xlsx"
    wb.save(EXPORT_DIR / name)
    return ok({"fileUrl": f"{config.PUBLIC_BASE_URL}/paytm/files/{name}", "totalCount": data["totalCount"]})


@router.get("/files/{name}", tags=["Paytm · Payments"], summary="Download an exported file (mock)")
def download(name: str):
    path = (EXPORT_DIR / name).resolve()
    if path.parent != EXPORT_DIR.resolve() or not path.exists():
        raise PaytmError("F", "404", "File not found")
    return FileResponse(path, filename=name)


@router.post("/theia/api/v2/fetchPaymentOptions", tags=["Paytm · Payments"], summary="Fetch Payment Options")
def fetch_payment_options(req: PaytmRequest, mid: str | None = Query(None), orderId: str | None = Query(None)):
    with tx() as c:
        return ok(svc.payment_options(c, _mid(req, mid), req.body.get("orderId") or orderId))


@router.post("/fetchBinDetail", tags=["Paytm · Payments"], summary="Fetch BIN Details")
def fetch_bin(req: PaytmRequest, mid: str | None = Query(None)):
    require(req.body, "bin")
    with tx() as c:
        return ok(svc.bin_detail(c, _mid(req, mid), str(req.body["bin"])))


@router.post("/theia/api/v1/fetchPcfDetails", tags=["Paytm · Payments"], summary="Fetch PCF (convenience fee) Details")
def fetch_pcf(req: PaytmRequest, mid: str | None = Query(None)):
    """Body: txnAmount{value} (mock: amount instead of a txnToken), payMethods[{payMethod}]."""
    b = req.body
    require(b, "txnAmount")
    methods = [p.get("payMethod") if isinstance(p, dict) else str(p) for p in b.get("payMethods") or []]
    with tx() as c:
        return ok(svc.pcf(c, _mid(req, mid), to_paise(b["txnAmount"], "txnAmount"), methods))


@router.post("/theia/api/v1/vpa/validate", tags=["Paytm · Payments"], summary="Validate VPA")
def validate_vpa(req: PaytmRequest, mid: str | None = Query(None)):
    require(req.body, "vpa")
    with tx() as c:
        return ok(svc.validate_vpa(c, _mid(req, mid), req.body["vpa"]))


# ======================================================================= Refunds

@router.post("/refund/apply", tags=["Paytm · Refunds"], summary="Refund")
def refund_apply(req: PaytmRequest):
    """Body: mid, txnType=REFUND, orderId, txnId, refId (unique), refundAmount. Answers PENDING;
    the mock settles it 10 s later (check with Refund Status)."""
    b = req.body
    require(b, "mid", "orderId", "txnId", "refId", "refundAmount")
    with tx() as c:
        body = svc.refund_apply(c, b["mid"], b["orderId"], b["txnId"], str(b["refId"]),
                                to_paise(b["refundAmount"], "refundAmount"))
    return ok(body, "PENDING", "601", "Refund request was raised for this transaction. But it is pending state.")


@router.post("/v2/refund/status", tags=["Paytm · Refunds"], summary="Refund Status")
def refund_status(req: PaytmRequest):
    b = req.body
    require(b, "mid", "orderId", "refId")
    with tx() as c:
        body, status = svc.refund_status(c, b["mid"], b["orderId"], str(b["refId"]))
    return ok(body, *status)


@router.post("/merchant-passbook/api/v1/refundList", tags=["Paytm · Refunds"], summary="Refund List")
def refund_list(req: PaytmRequest):
    """Body: mid, startDate, endDate (max 31 days), pageNum, pageSize."""
    b = req.body
    num, size = page(b)
    with tx() as c:
        return ok(svc.refund_list(c, b.get("mid"), clock.parse_dt(b.get("startDate")),
                                  clock.parse_dt(b.get("endDate"), end_of_day=True), num, size))


# ======================================================================= Settlements

@router.post("/merchant-settlement-service/settlement/list/v2", tags=["Paytm · Settlements"], summary="Settlement List v2")
def settlement_list(req: PaytmRequest):
    """Body: mid, startDate, endDate (settled dates, max 31 days), pageNum, pageSize. One line per settlement."""
    b = req.body
    num, size = page(b)
    with tx() as c:
        return ok(svc.settlements(c, b.get("mid"), clock.parse_dt(b.get("startDate")),
                                  clock.parse_dt(b.get("endDate"), end_of_day=True), num, size))


@router.post("/merchant-settlement/SettlementOrderDetail", tags=["Paytm · Settlements"],
             summary="Settlement Order Detail (bill list)")
def settlement_orders(req: PaytmRequest):
    """Body: mid, startDate, endDate (settled dates), pageNum, pageSize. Every transaction in those settlements."""
    b = req.body
    num, size = page(b, default_size=50)
    with tx() as c:
        return ok(svc.settlement_orders(c, b.get("mid"), clock.parse_dt(b.get("startDate")),
                                        clock.parse_dt(b.get("endDate"), end_of_day=True), num, size))


# ======================================================================= Payment links

LINK_OK = ("SUCCESS", "200", "Success")


@router.post("/link/create", tags=["Paytm · Payment Links"], summary="Create Link")
def link_create(req: PaytmRequest):
    """Body: mid, linkType (FIXED/GENERIC), linkName, linkDescription, amount,
    customerContact{customerName, customerEmail, customerMobile}, expiryDate, sendSms, sendEmail."""
    b = req.body
    require(b, "mid", "amount")
    with tx() as c:
        return ok(svc.link_create(c, b["mid"], b, to_paise(b["amount"]), clock.parse_dt(b.get("expiryDate"))),
                  *LINK_OK)


@router.post("/link/fetch", tags=["Paytm · Payment Links"], summary="Fetch Link")
def link_fetch(req: PaytmRequest):
    """Body: mid, and either linkId or pageNo/pageSize (newest first)."""
    b = req.body
    num, size = page(b, "pageNo", "pageSize", default_size=10)
    with tx() as c:
        return ok(svc.link_fetch(c, b.get("mid"), b.get("linkId"), num, size), *LINK_OK)


@router.post("/link/update", tags=["Paytm · Payment Links"], summary="Update Link")
def link_update(req: PaytmRequest):
    """Body: mid, linkId, and any of amount, linkDescription, expiryDate, customerContact."""
    b = req.body
    require(b, "mid", "linkId")
    values = {}
    if b.get("amount") is not None:
        values["amount_paise"] = to_paise(b["amount"])
    if b.get("linkDescription") is not None:
        values["link_description"] = b["linkDescription"]
    if b.get("expiryDate"):
        values["expiry_time"] = clock.ts(clock.parse_dt(b["expiryDate"]))
    contact = b.get("customerContact") or {}
    for src, col in (("customerName", "customer_name"), ("customerEmail", "customer_email"),
                     ("customerMobile", "customer_phone")):
        if contact.get(src) is not None:
            values[col] = contact[src]
    with tx() as c:
        return ok(svc.link_update(c, b["mid"], b["linkId"], values), *LINK_OK)


@router.post("/link/expire", tags=["Paytm · Payment Links"], summary="Expire Link")
def link_expire(req: PaytmRequest):
    b = req.body
    require(b, "mid", "linkId")
    with tx() as c:
        r = svc.link_get(c, b["mid"], b["linkId"])
        if r["status"] == "ACTIVE":
            from ..db import update
            update(c, "backup_paytm_payment_links", {"id": r["id"]}, {"status": "EXPIRED", "updated_at": clock.ts()})
        return ok(svc.link_view(svc.link_get(c, b["mid"], b["linkId"])), *LINK_OK)


@router.post("/link/fetchTransaction", tags=["Paytm · Payment Links"], summary="Fetch Transaction (by link)")
def link_fetch_transaction(req: PaytmRequest):
    b = req.body
    require(b, "mid", "linkId")
    with tx() as c:
        return ok(svc.link_transactions(c, b["mid"], b["linkId"]), *LINK_OK)


@router.post("/link/resendNotification", tags=["Paytm · Payment Links"], summary="Resend Notification")
def link_resend(req: PaytmRequest):
    """Mock: records a 'link_notification_sent' event; nothing is actually sent."""
    b = req.body
    require(b, "mid", "linkId")
    with tx() as c:
        r = svc.link_get(c, b["mid"], b["linkId"])
        m = svc.merchant(c, b["mid"])
        svc._event(c, m["shop_id"], "system", "link_notification_sent",
                   {"linkId": r["paytm_link_id"], "customerMobile": r["customer_phone"]})
    return ok({"linkId": int(b["linkId"]), "notificationSent": True}, *LINK_OK)


@router.get("/links/{link_id}", response_class=HTMLResponse, tags=["Paytm · Simulator"],
            summary="Payment link page (mock)")
def link_page(link_id: str):
    """What the customer sees when they open a payment link. The button pays it through the simulator."""
    with tx() as c:
        from ..db import one
        r = one(c, "SELECT * FROM backup_paytm_payment_links WHERE paytm_link_id = :l", l=link_id)
        if r:
            r = svc.link_get(c, r["paytm_mid"], link_id)
            shop = one(c, """SELECT s.name FROM shops s JOIN merchants m ON m.id = s.merchant_id
                             WHERE m.paytm_mid = :mid""", mid=r["paytm_mid"])["name"]
    if not r:
        return HTMLResponse("<h1>Link not found</h1>", status_code=404)
    amount = f"₹{r['amount_paise'] / 100:,.2f}"
    active = r["status"] == "ACTIVE"
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Pay {escape(shop)}</title>
<style>body{{font-family:system-ui,sans-serif;background:#F4F7FB;color:#0B1A33;margin:0;padding:24px}}
.card{{max-width:420px;margin:auto;background:#fff;border-radius:12px;padding:24px;box-shadow:0 1px 2px rgb(11 26 51/.08)}}
h1{{font-size:22px;color:#002E6E}}.amt{{font-size:32px;font-weight:700}}button{{width:100%;height:48px;border:0;
border-radius:12px;background:#002E6E;color:#fff;font-size:16px;font-weight:600;cursor:pointer}}
.muted{{color:#4A5B75;font-size:13px}}</style></head><body><div class="card">
<p class="muted">Demo payment page · no real money moves</p><h1>{escape(shop)}</h1>
<p>{escape(r['link_description'] or 'Payment')}</p><p class="amt">{amount}</p>
<p class="muted">Status: {escape(r['status'])}</p>
{'<button onclick="pay()">Pay with Paytm (demo)</button>' if active else ''}<p id="msg"></p></div>
<script>async function pay(){{const r=await fetch('../sim/pay-link',{{method:'POST',headers:{{'Content-Type':'application/json'}},
body:JSON.stringify({{linkId:'{escape(link_id)}'}})}});const j=await r.json();
document.getElementById('msg').textContent=j.body.resultInfo.resultMsg+' · Txn '+(j.body.txnInfo||{{}}).TXNID;
setTimeout(()=>location.reload(),1200)}}</script></body></html>""")


# ======================================================================= QR

@router.post("/paymentservices/qr/create", tags=["Paytm · QR"], summary="Create QR Code")
def qr_create(req: PaytmRequest):
    """Body: mid, orderId, amount, businessType=UPI_QR_CODE, posId. With an amount: dynamic QR + PENDING order.
    Mock: image is null (render qrData on the client)."""
    b = req.body
    require(b, "mid")
    amount = to_paise(b["amount"]) if b.get("amount") not in (None, "") else None
    with tx() as c:
        return ok(svc.qr_create(c, b["mid"], b.get("orderId"), amount, b.get("posId")), "SUCCESS", "QR_0001", "SUCCESS")


# ======================================================================= Subscriptions

SUB_OK = ("SUCCESS", "0000", "Success")


@router.post("/subscription/create", tags=["Paytm · Subscriptions"], summary="Initiate Subscription")
def sub_create(req: PaytmRequest, mid: str | None = Query(None)):
    """Body: mid, orderId, txnAmount{value}, subscriptionAmountType, subscriptionMaxAmount,
    subscriptionFrequencyUnit (DAY/WEEK/MONTH/YEAR), subscriptionFrequency, subscriptionStartDate,
    subscriptionExpiryDate, userInfo{custId}. Mock: the mandate is approved at once (status ACTIVE)."""
    b = req.body
    require({"txnAmount": b.get("txnAmount")}, "txnAmount")
    with tx() as c:
        return ok(svc.sub_create(c, _mid(req, mid), b, to_paise(b["txnAmount"], "txnAmount")), *SUB_OK)


@router.post("/subscription/checkStatus", tags=["Paytm · Subscriptions"], summary="Fetch Subscription Status")
def sub_status(req: PaytmRequest):
    b = req.body
    require(b, "mid", "subsId")
    with tx() as c:
        return ok(svc.sub_view(svc.sub_get(c, b["mid"], b["subsId"])), *SUB_OK)


@router.post("/subscription/cancel", tags=["Paytm · Subscriptions"], summary="Cancel Subscription")
def sub_cancel(req: PaytmRequest):
    b = req.body
    require(b, "mid", "subsId")
    with tx() as c:
        return ok(svc.sub_set_status(c, b["mid"], b["subsId"], "CANCELLED"), *SUB_OK)


@router.post("/subscription/subscription/status/modify", tags=["Paytm · Subscriptions"],
             summary="Pause / Resume Subscription")
def sub_modify(req: PaytmRequest):
    """Body: mid, subsId, status = PAUSE or RESUME."""
    b = req.body
    require(b, "mid", "subsId", "status")
    target = {"PAUSE": "PAUSED", "PAUSED": "PAUSED", "RESUME": "ACTIVE", "ACTIVE": "ACTIVE"}.get(str(b["status"]).upper())
    if not target:
        raise PaytmError("FAILURE", "1001", "status must be PAUSE or RESUME")
    with tx() as c:
        return ok(svc.sub_set_status(c, b["mid"], b["subsId"], target), *SUB_OK)


# ======================================================================= Simulator (mock only)

class PayLink(BaseModel):
    linkId: str
    payerVpa: str | None = None
    amount: str | None = None  # GENERIC links only


class PayQR(BaseModel):
    mid: str
    amount: str | None = None   # required for a static QR payment
    orderId: str | None = None  # pay a dynamic QR's pending order
    payerVpa: str | None = None
    paymentMode: str = "UPI"


@router.post("/sim/pay-link", tags=["Paytm · Simulator"], summary="Customer pays a payment link (mock)")
def sim_pay_link(p: PayLink):
    """Creates the order + transaction, marks a FIXED link COMPLETED, and writes webhook/Soundbox events."""
    with tx() as c:
        info = svc.link_pay(c, p.linkId, p.payerVpa, to_paise(p.amount) if p.amount else None)
    return ok({"txnInfo": info})


@router.post("/sim/pay-qr", tags=["Paytm · Simulator"], summary="Customer scans the shop QR and pays (mock)")
def sim_pay_qr(p: PayQR):
    """With orderId: completes a dynamic QR's pending order. Otherwise: a static-QR payment of `amount`."""
    with tx() as c:
        if p.orderId:
            o = svc.pending_order(c, p.mid, p.orderId)
        else:
            if not p.amount:
                raise PaytmError("F", "1001", "amount is required for a static QR payment")
            o = svc.initiate(c, p.mid, svc.new_order_id("SQR"), to_paise(p.amount), None)
        info = svc.complete(c, o, p.paymentMode.upper(), p.payerVpa)
    return ok({"txnInfo": info})


@router.get("/sim/merchants", tags=["Paytm · Simulator"], summary="List merchants and their MIDs (mock)")
def sim_merchants():
    from ..db import all_
    with tx() as c:
        rows = all_(c, """SELECT m.paytm_mid AS mid, m.name AS merchant, s.name AS shop, m.segment,
                                 s.device_type, s.area FROM merchants m JOIN shops s ON s.merchant_id = m.id
                          ORDER BY CASE m.name WHEN 'Sunita Patil' THEN 0 WHEN 'Raju Sabziwala' THEN 1 ELSE 2 END,
                                   s.name""")
    return {"merchants": rows, "demoNow": clock.ts(), "rangeHint": f"{(clock.today() - timedelta(days=7))}..{clock.today()}"}
