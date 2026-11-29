"""What Paytm does, against the backup_paytm_* tables. Routes call these inside a transaction.

Amounts are paise internally and rupee strings ("450.00") in responses.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import uuid
from datetime import datetime, timedelta

from sqlalchemy import Connection

from .. import clock, config
from ..db import all_, insert, one, scalar, update
from .envelope import PaytmError, rupees

BANKS = ["State Bank of India", "HDFC Bank", "ICICI Bank", "Axis Bank", "Kotak Mahindra Bank",
         "Bank of Maharashtra", "Paytm Payments Bank"]
VPA_RE = re.compile(r"^[A-Za-z0-9.\-_]{2,256}@[A-Za-z]{2,64}$")
MAX_RANGE_DAYS = 31


def payer_hash(payer: str | None) -> str | None:
    return hashlib.sha256(payer.encode()).hexdigest()[:32] if payer else None


# ---------------------------------------------------------------- lookups

def merchant(conn: Connection, mid: str | None) -> dict:
    if not mid:
        raise PaytmError("F", "1001", "Request parameters are not valid: missing mid")
    m = one(conn, """SELECT m.id AS merchant_id, m.name AS merchant_name, m.paytm_mid, m.language,
                            s.id AS shop_id, s.name AS shop_name, s.device_type
                     FROM merchants m JOIN shops s ON s.merchant_id = m.id WHERE m.paytm_mid = :mid""", mid=mid)
    if not m:
        raise PaytmError("F", "2004", "Invalid MID")
    return m


def date_range(start: datetime | None, end: datetime | None, max_days: int = MAX_RANGE_DAYS):
    if not start or not end:
        raise PaytmError("F", "1001", "Request parameters are not valid: start and end dates are required")
    if end < start:
        raise PaytmError("F", "1001", "End date is before start date")
    if (end - start).days > max_days:
        raise PaytmError("F", "1001", f"Date range cannot be more than {max_days} days")
    return clock.ts(start), clock.ts(end)


def _new_txn_id(conn: Connection, now: datetime) -> str:
    while True:
        t = f"{now:%Y%m%d}{random.randrange(10**13, 10**14)}"
        if not scalar(conn, "SELECT 1 FROM backup_paytm_transactions WHERE paytm_txn_id = :t", t=t):
            return t


def new_order_id(prefix: str = "ORD") -> str:
    now = clock.now()
    return f"{prefix}{now:%Y%m%d%H%M%S}{random.randrange(1000, 9999)}"


def _event(conn: Connection, shop_id: str, source: str, type_: str, payload: dict, at: datetime | None = None):
    insert(conn, "events", {"shop_id": shop_id, "source": source, "type": type_, "payload": json.dumps(payload),
                            "occurred_at": clock.ts(at), "processed_at": None})


# ---------------------------------------------------------------- orders & transactions

def initiate(conn: Connection, mid: str, order_id: str, amount_paise: int, cust_id: str | None) -> dict:
    merchant(conn, mid)
    existing = one(conn, "SELECT * FROM backup_paytm_orders WHERE paytm_order_id = :o", o=order_id)
    if existing:
        if existing["paytm_mid"] != mid or existing["status"] != "PENDING":
            raise PaytmError("F", "325", "Duplicate Order Id.")
        return existing
    now = clock.ts()
    return insert(conn, "backup_paytm_orders", {
        "paytm_order_id": order_id, "paytm_mid": mid, "paytm_txn_id": None, "cust_id": cust_id,
        "amount_paise": amount_paise, "currency": "INR", "payment_mode": None, "status": "PENDING",
        "txn_token": uuid.uuid4().hex, "created_at": now, "updated_at": now, "source": "local_mock"})


def pending_order(conn: Connection, mid: str, order_id: str, txn_token: str | None = None) -> dict:
    o = one(conn, "SELECT * FROM backup_paytm_orders WHERE paytm_order_id = :o AND paytm_mid = :mid",
            o=order_id, mid=mid)
    if not o:
        raise PaytmError("F", "334", "Invalid Order Id.")
    if txn_token is not None and txn_token != o["txn_token"]:
        raise PaytmError("F", "1006", "Your Session has expired.")
    if o["status"] != "PENDING":
        raise PaytmError("F", "2023", f"Order already processed (status {o['status']}).")
    return o


def complete(conn: Connection, o: dict, payment_mode: str = "UPI", payer: str | None = None,
             link_id: str | None = None) -> dict:
    """Customer pays a PENDING order. A payer VPA containing 'fail' makes the payment fail."""
    m = merchant(conn, o["paytm_mid"])
    now_dt = clock.now()
    now = clock.ts(now_dt)
    success = not (payer and "fail" in payer.lower())
    txn_id = _new_txn_id(conn, now_dt)
    status = "SUCCESS" if success else "FAILED"
    resp = ({"STATUS": "TXN_SUCCESS", "RESPCODE": "01", "RESPMSG": "Txn Success"} if success
            else {"STATUS": "TXN_FAILURE", "RESPCODE": "227", "RESPMSG": "Payment declined by bank"})
    insert(conn, "backup_paytm_transactions", {
        "paytm_txn_id": txn_id, "paytm_order_id": o["paytm_order_id"], "paytm_mid": o["paytm_mid"],
        "amount_paise": o["amount_paise"], "payment_mode": payment_mode, "payer_hash": payer_hash(payer),
        "status": status, "txn_token": o["txn_token"], "response_json": json.dumps(resp),
        "created_at": now, "updated_at": now, "source": "local_mock"})
    update(conn, "backup_paytm_orders", {"id": o["id"]},
           {"status": status, "paytm_txn_id": txn_id, "payment_mode": payment_mode, "updated_at": now})
    if link_id:
        insert(conn, "backup_paytm_link_transactions", {
            "paytm_link_id": link_id, "paytm_order_id": o["paytm_order_id"], "paytm_txn_id": txn_id,
            "amount_paise": o["amount_paise"], "status": status, "created_at": now, "source": "local_mock"})
    if success:
        payload = {"orderId": o["paytm_order_id"], "txnId": txn_id, "amount_paise": o["amount_paise"],
                   "paymentMode": payment_mode, "linkId": link_id}
        _event(conn, m["shop_id"], "webhook", "payment_success", payload, now_dt)
        if m["device_type"] == "soundbox" and not scalar(
                conn, "SELECT 1 FROM device_health WHERE shop_id = :s AND status = 'silent'", s=m["shop_id"]):
            _event(conn, m["shop_id"], "soundbox", "payment_received",
                   {"amount_paise": o["amount_paise"], "paytm_txn_id": txn_id, "announced": True},
                   now_dt + timedelta(seconds=2))
    return txn_info(conn, txn_id)


def txn_info(conn: Connection, txn_id: str) -> dict:
    t = one(conn, "SELECT * FROM backup_paytm_transactions WHERE paytm_txn_id = :t", t=txn_id)
    resp = json.loads(t["response_json"] or "{}")
    return {"TXNID": t["paytm_txn_id"], "BANKTXNID": _bank_txn(t["paytm_txn_id"]), "ORDERID": t["paytm_order_id"],
            "TXNAMOUNT": rupees(t["amount_paise"]), "STATUS": resp.get("STATUS", "TXN_" + t["status"]),
            "TXNTYPE": "SALE", "GATEWAYNAME": "PPBL" if t["payment_mode"] == "UPI" else "HDFC",
            "RESPCODE": resp.get("RESPCODE", "01"), "RESPMSG": resp.get("RESPMSG", ""),
            "BANKNAME": _bank(t["paytm_txn_id"]), "MID": t["paytm_mid"], "PAYMENTMODE": t["payment_mode"],
            "REFUNDAMT": rupees(_refunded(conn, t["paytm_txn_id"])), "TXNDATE": t["created_at"]}


def _bank(txn_id: str) -> str:
    return BANKS[int(hashlib.md5(txn_id.encode()).hexdigest(), 16) % len(BANKS)]


def _bank_txn(txn_id: str) -> str:
    return str(int(hashlib.md5(("b" + txn_id).encode()).hexdigest(), 16))[:12]


def _refunded(conn: Connection, txn_id: str) -> int:
    return scalar(conn, """SELECT COALESCE(SUM(amount_paise), 0) FROM backup_paytm_refunds
                           WHERE paytm_txn_id = :t AND status IN ('SUCCESS','PENDING','INITIATED')""", t=txn_id)


def order_status(conn: Connection, mid: str, order_id: str | None = None, txn_id: str | None = None) -> tuple[dict, tuple]:
    """Body + (resultStatus, code, msg) shaped like Paytm's v3 Transaction Status API."""
    merchant(conn, mid)
    if txn_id:
        o = one(conn, """SELECT o.* FROM backup_paytm_orders o JOIN backup_paytm_transactions t
                         ON t.paytm_order_id = o.paytm_order_id
                         WHERE t.paytm_txn_id = :t AND o.paytm_mid = :mid""", t=txn_id, mid=mid)
    else:
        o = one(conn, "SELECT * FROM backup_paytm_orders WHERE paytm_order_id = :o AND paytm_mid = :mid",
                o=order_id, mid=mid)
    if not o:
        raise PaytmError("TXN_FAILURE", "334", "Invalid Order Id.")
    body = {"orderId": o["paytm_order_id"], "mid": mid, "txnAmount": rupees(o["amount_paise"]), "txnType": "SALE",
            "paymentMode": o["payment_mode"], "txnDate": o["created_at"]}
    if o["status"] == "PENDING":
        return body, ("PENDING", "400", "Transaction status not confirmed yet.")
    t = txn_info(conn, txn_id or o["paytm_txn_id"])
    body.update(txnId=t["TXNID"], bankTxnId=t["BANKTXNID"], gatewayName=t["GATEWAYNAME"], bankName=t["BANKNAME"],
                refundAmt=t["REFUNDAMT"], txnDate=t["TXNDATE"])
    if t["STATUS"] == "TXN_SUCCESS":
        return body, ("TXN_SUCCESS", "01", "Txn Success")
    return body, ("TXN_FAILURE", t["RESPCODE"], t["RESPMSG"])


def list_orders(conn: Connection, mid: str, start: datetime | None, end: datetime | None, status: str | None,
                page_num: int, page_size: int, order_id: str | None = None, txn_id: str | None = None) -> dict:
    merchant(conn, mid)
    s, e = date_range(start, end)
    where = ["o.paytm_mid = :mid", "o.created_at BETWEEN :s AND :e"]
    params = {"mid": mid, "s": s, "e": e}
    if status and status.upper() not in ("ALL", ""):
        where.append("o.status = :st")
        params["st"] = {"TXN_SUCCESS": "SUCCESS", "TXN_FAILURE": "FAILED"}.get(status.upper(), status.upper())
    if order_id:
        where.append("o.paytm_order_id = :oid")
        params["oid"] = order_id
    if txn_id:
        where.append("o.paytm_txn_id = :tid")
        params["tid"] = txn_id
    cond = " AND ".join(where)
    total = scalar(conn, f"SELECT COUNT(*) FROM backup_paytm_orders o WHERE {cond}", **params)
    rows = all_(conn, f"""SELECT o.*, t.payer_hash FROM backup_paytm_orders o
                          LEFT JOIN backup_paytm_transactions t ON t.paytm_txn_id = o.paytm_txn_id
                          WHERE {cond} ORDER BY o.created_at DESC LIMIT :lim OFFSET :off""",
                **params, lim=page_size, off=(page_num - 1) * page_size)
    return {"totalCount": total, "pageNumber": page_num, "pageSize": page_size, "orders": [
        {"orderId": r["paytm_order_id"], "txnId": r["paytm_txn_id"], "amount": rupees(r["amount_paise"]),
         "currency": r["currency"], "payMode": r["payment_mode"], "orderStatus": r["status"],
         "orderCreatedTime": r["created_at"], "orderCompletedTime": r["updated_at"],
         "customerId": r["cust_id"], "payerHash": r["payer_hash"]} for r in rows]}


# ---------------------------------------------------------------- refunds

def refund_apply(conn: Connection, mid: str, order_id: str, txn_id: str, ref_id: str, amount_paise: int) -> dict:
    merchant(conn, mid)
    t = one(conn, """SELECT * FROM backup_paytm_transactions WHERE paytm_txn_id = :t AND paytm_order_id = :o
                     AND paytm_mid = :mid""", t=txn_id, o=order_id, mid=mid)
    if not t:
        raise PaytmError("TXN_FAILURE", "334", "Invalid Order Id or Txn Id.")
    if t["status"] != "SUCCESS":
        raise PaytmError("TXN_FAILURE", "620", "Refund is not allowed on an unsuccessful transaction.")
    if scalar(conn, "SELECT 1 FROM backup_paytm_refunds WHERE paytm_ref_id = :r", r=ref_id):
        raise PaytmError("TXN_FAILURE", "631", "Duplicate refId.")
    if amount_paise > t["amount_paise"] - _refunded(conn, txn_id):
        raise PaytmError("TXN_FAILURE", "617", "Refund amount exceeds the refundable amount.")
    now = clock.ts()
    r = insert(conn, "backup_paytm_refunds", {
        "paytm_ref_id": ref_id, "paytm_order_id": order_id, "paytm_txn_id": txn_id, "amount_paise": amount_paise,
        "preferred_destination": "TO_SOURCE", "status": "PENDING", "failure_reason": None,
        "created_at": now, "updated_at": now, "source": "local_mock"})
    return {"txnTimestamp": now, "orderId": order_id, "mid": mid, "refId": ref_id, "txnId": txn_id,
            "refundAmount": rupees(amount_paise), "refundId": _refund_id(r["id"])}


def _refund_id(row_id: str) -> str:
    return str(int(uuid.UUID(row_id).hex[:16], 16))


def refund_status(conn: Connection, mid: str, order_id: str, ref_id: str) -> tuple[dict, tuple]:
    merchant(conn, mid)
    r = one(conn, """SELECT r.*, t.amount_paise AS txn_amount, t.payment_mode FROM backup_paytm_refunds r
                     JOIN backup_paytm_transactions t ON t.paytm_txn_id = r.paytm_txn_id
                     WHERE r.paytm_order_id = :o AND r.paytm_ref_id = :ref AND t.paytm_mid = :mid""",
            o=order_id, ref=ref_id, mid=mid)
    if not r:
        raise PaytmError("TXN_FAILURE", "631", "Record not found.")
    # The mock settles a refund 10 seconds (demo clock) after it was raised.
    if r["status"] == "PENDING" and clock.now() - clock.parse_dt(r["created_at"]) >= timedelta(seconds=10):
        update(conn, "backup_paytm_refunds", {"id": r["id"]}, {"status": "SUCCESS", "updated_at": clock.ts()})
        r["status"] = "SUCCESS"
    body = {"orderId": order_id, "mid": mid, "refId": ref_id, "txnId": r["paytm_txn_id"],
            "refundId": _refund_id(r["id"]), "refundAmount": rupees(r["amount_paise"]),
            "txnAmount": rupees(r["txn_amount"]), "totalRefundAmount": rupees(_refunded(conn, r["paytm_txn_id"])),
            "txnTimestamp": r["created_at"], "acceptRefundTimestamp": r["created_at"],
            "refundDetailInfoList": [{"refundType": r["preferred_destination"], "payMethod": r["payment_mode"],
                                      "refundAmount": rupees(r["amount_paise"])}]}
    if r["status"] == "SUCCESS":
        return body, ("TXN_SUCCESS", "10", "Refund Successfull")
    if r["status"] == "FAILED":
        return body, ("TXN_FAILURE", "619", r["failure_reason"] or "Refund failed")
    return body, ("PENDING", "601", "Refund request was raised for this transaction. But it is pending state.")


def refund_list(conn: Connection, mid: str, start: datetime | None, end: datetime | None,
                page_num: int, page_size: int) -> dict:
    merchant(conn, mid)
    s, e = date_range(start, end)
    cond = "t.paytm_mid = :mid AND r.created_at BETWEEN :s AND :e"
    total = scalar(conn, f"""SELECT COUNT(*) FROM backup_paytm_refunds r JOIN backup_paytm_transactions t
                             ON t.paytm_txn_id = r.paytm_txn_id WHERE {cond}""", mid=mid, s=s, e=e)
    rows = all_(conn, f"""SELECT r.* FROM backup_paytm_refunds r JOIN backup_paytm_transactions t
                          ON t.paytm_txn_id = r.paytm_txn_id WHERE {cond}
                          ORDER BY r.created_at DESC LIMIT :lim OFFSET :off""",
                mid=mid, s=s, e=e, lim=page_size, off=(page_num - 1) * page_size)
    return {"totalCount": total, "pageNum": page_num, "pageSize": page_size, "orders": [
        {"orderId": r["paytm_order_id"], "txnId": r["paytm_txn_id"], "refId": r["paytm_ref_id"],
         "refundId": _refund_id(r["id"]), "refundAmount": rupees(r["amount_paise"]), "status": r["status"],
         "refundType": r["preferred_destination"], "acceptRefundTimestamp": r["created_at"],
         "lastUpdatedTimestamp": r["updated_at"]} for r in rows]}


# ---------------------------------------------------------------- settlements

def settlements(conn: Connection, mid: str, start: datetime | None, end: datetime | None,
                page_num: int, page_size: int) -> dict:
    merchant(conn, mid)
    s, e = (start.date().isoformat(), end.date().isoformat()) if start and end else (None, None)
    date_range(start, end)
    total = scalar(conn, """SELECT COUNT(*) FROM backup_paytm_settlements WHERE paytm_mid = :mid
                            AND settled_date BETWEEN :s AND :e""", mid=mid, s=s, e=e)
    rows = all_(conn, """SELECT * FROM backup_paytm_settlements WHERE paytm_mid = :mid
                         AND settled_date BETWEEN :s AND :e ORDER BY settled_date DESC LIMIT :lim OFFSET :off""",
                mid=mid, s=s, e=e, lim=page_size, off=(page_num - 1) * page_size)
    return {"totalCount": total, "pageNum": page_num, "pageSize": page_size, "settlementList": [
        {"settlementId": r["paytm_settlement_id"], "settledDate": r["settled_date"],
         "settledAmount": rupees(r["total_amount_paise"]), "txnCount": r["txn_count"],
         "utrNo": "UTR" + r["paytm_settlement_id"][-12:], "status": "SETTLED",
         "summaryType": r["summary_type"]} for r in rows]}


def settlement_orders(conn: Connection, mid: str, start: datetime | None, end: datetime | None,
                      page_num: int, page_size: int) -> dict:
    """Every transaction settled in the range (settled the day after it happened)."""
    merchant(conn, mid)
    date_range(start, end)
    s = (start - timedelta(days=1)).date().isoformat()
    e = (end - timedelta(days=1)).date().isoformat()
    total = scalar(conn, """SELECT COUNT(*) FROM backup_paytm_transactions WHERE paytm_mid = :mid
                            AND status = 'SUCCESS' AND substr(created_at, 1, 10) BETWEEN :s AND :e
                            AND substr(created_at, 1, 10) < :today""", mid=mid, s=s, e=e,
                   today=clock.today().isoformat())
    rows = all_(conn, """SELECT * FROM backup_paytm_transactions WHERE paytm_mid = :mid AND status = 'SUCCESS'
                         AND substr(created_at, 1, 10) BETWEEN :s AND :e AND substr(created_at, 1, 10) < :today
                         ORDER BY created_at DESC LIMIT :lim OFFSET :off""",
                mid=mid, s=s, e=e, today=clock.today().isoformat(), lim=page_size,
                off=(page_num - 1) * page_size)
    out = []
    for r in rows:
        settled = (clock.parse_dt(r["created_at"]) + timedelta(days=1)).date()
        out.append({"orderId": r["paytm_order_id"], "txnId": r["paytm_txn_id"], "txnAmount": rupees(r["amount_paise"]),
                    "txnDate": r["created_at"], "payMode": r["payment_mode"], "settledDate": settled.isoformat(),
                    "settlementId": f"STL{mid[-8:]}{(settled - timedelta(days=1)):%Y%m%d}",
                    "commission": "0.00", "gst": "0.00", "netAmount": rupees(r["amount_paise"])})
    return {"totalCount": total, "pageNum": page_num, "pageSize": page_size, "settlementTransactionList": out}


# ---------------------------------------------------------------- payment links

def link_url(link_id: str) -> str:
    return f"{config.PUBLIC_BASE_URL}/paytm/links/{link_id}"


def link_view(r: dict) -> dict:
    return {"linkId": int(r["paytm_link_id"]), "linkType": r["link_type"], "linkName": r["link_name"],
            "linkDescription": r["link_description"], "amount": rupees(r["amount_paise"]),
            "shortUrl": r["link_url"], "longUrl": r["link_url"], "expiryDate": r["expiry_time"],
            "isActive": r["status"] == "ACTIVE", "status": r["status"], "createdDate": r["created_at"],
            "customerContact": {"customerName": r["customer_name"], "customerEmail": r["customer_email"],
                                "customerMobile": r["customer_phone"]}}


def link_create(conn: Connection, mid: str, body: dict, amount_paise: int, expiry: datetime | None) -> dict:
    merchant(conn, mid)
    while True:
        link_id = str(random.randrange(10**8, 10**9))
        if not scalar(conn, "SELECT 1 FROM backup_paytm_payment_links WHERE paytm_link_id = :l", l=link_id):
            break
    contact = body.get("customerContact") or {}
    now = clock.ts()
    r = insert(conn, "backup_paytm_payment_links", {
        "paytm_link_id": link_id, "paytm_mid": mid, "link_url": link_url(link_id),
        "link_type": (body.get("linkType") or "FIXED").upper(), "link_name": body.get("linkName"),
        "link_description": body.get("linkDescription"), "customer_name": contact.get("customerName"),
        "customer_email": contact.get("customerEmail"), "customer_phone": contact.get("customerMobile"),
        "amount_paise": amount_paise, "expiry_time": clock.ts(expiry or clock.now() + timedelta(days=7)),
        "status": "ACTIVE", "created_at": now, "updated_at": now, "source": "local_mock"})
    return link_view(r)


def link_get(conn: Connection, mid: str, link_id) -> dict:
    r = one(conn, "SELECT * FROM backup_paytm_payment_links WHERE paytm_link_id = :l AND paytm_mid = :mid",
            l=str(link_id), mid=mid)
    if not r:
        raise PaytmError("FAILED", "LL_6005", "Link does not exist.")
    if r["status"] == "ACTIVE" and r["expiry_time"] and clock.parse_dt(r["expiry_time"]) < clock.now():
        update(conn, "backup_paytm_payment_links", {"id": r["id"]}, {"status": "EXPIRED", "updated_at": clock.ts()})
        r["status"] = "EXPIRED"
    return r


def link_fetch(conn: Connection, mid: str, link_id, page_num: int, page_size: int) -> dict:
    merchant(conn, mid)
    if link_id:
        return {"links": [link_view(link_get(conn, mid, link_id))], "totalCount": 1}
    total = scalar(conn, "SELECT COUNT(*) FROM backup_paytm_payment_links WHERE paytm_mid = :mid", mid=mid)
    rows = all_(conn, """SELECT * FROM backup_paytm_payment_links WHERE paytm_mid = :mid
                         ORDER BY created_at DESC LIMIT :lim OFFSET :off""",
                mid=mid, lim=page_size, off=(page_num - 1) * page_size)
    return {"links": [link_view(r) for r in rows], "totalCount": total, "pageNo": page_num, "pageSize": page_size}


def link_update(conn: Connection, mid: str, link_id, values: dict) -> dict:
    r = link_get(conn, mid, link_id)
    if r["status"] != "ACTIVE":
        raise PaytmError("FAILED", "LL_6007", f"Link is not active (status {r['status']}).")
    if values:
        values["updated_at"] = clock.ts()
        update(conn, "backup_paytm_payment_links", {"id": r["id"]}, values)
    return link_view(link_get(conn, mid, link_id))


def link_transactions(conn: Connection, mid: str, link_id) -> dict:
    link_get(conn, mid, link_id)
    rows = all_(conn, """SELECT lt.*, t.payment_mode FROM backup_paytm_link_transactions lt
                         LEFT JOIN backup_paytm_transactions t ON t.paytm_txn_id = lt.paytm_txn_id
                         WHERE lt.paytm_link_id = :l ORDER BY lt.created_at DESC""", l=str(link_id))
    return {"linkId": int(link_id), "totalCount": len(rows), "orders": [
        {"orderId": r["paytm_order_id"], "txnId": r["paytm_txn_id"], "txnAmount": rupees(r["amount_paise"]),
         "orderStatus": r["status"], "txnDate": r["created_at"], "payMode": r["payment_mode"]} for r in rows]}


def link_pay(conn: Connection, link_id, payer: str | None, amount_paise: int | None = None) -> dict:
    """Simulator: a customer pays a link."""
    r = one(conn, "SELECT * FROM backup_paytm_payment_links WHERE paytm_link_id = :l", l=str(link_id))
    if not r:
        raise PaytmError("FAILED", "LL_6005", "Link does not exist.")
    r = link_get(conn, r["paytm_mid"], link_id)
    if r["status"] != "ACTIVE":
        raise PaytmError("FAILED", "LL_6007", f"Link is not active (status {r['status']}).")
    amt = r["amount_paise"] if r["link_type"] == "FIXED" or not amount_paise else amount_paise
    o = initiate(conn, r["paytm_mid"], new_order_id("LNK"), amt, None)
    info = complete(conn, o, "UPI", payer, link_id=str(link_id))
    if info["STATUS"] == "TXN_SUCCESS" and r["link_type"] == "FIXED":
        update(conn, "backup_paytm_payment_links", {"id": r["id"]}, {"status": "COMPLETED", "updated_at": clock.ts()})
    return info


# ---------------------------------------------------------------- QR, VPA, options, fees

def qr_create(conn: Connection, mid: str, order_id: str | None, amount_paise: int | None, pos_id: str | None) -> dict:
    m = merchant(conn, mid)
    qr_type = "DYNAMIC" if amount_paise else "STATIC"
    if qr_type == "DYNAMIC":
        order_id = order_id or new_order_id("QR")
        initiate(conn, mid, order_id, amount_paise, None)
    qr_id = f"QR{random.randrange(10**11, 10**12)}"
    data = f"upi://pay?pa={mid.lower()}@paytm&pn={m['shop_name'].replace(' ', '%20')}&mc=5411"
    if amount_paise:
        data += f"&am={rupees(amount_paise)}&tr={order_id}"
    insert(conn, "backup_paytm_qr_codes", {
        "paytm_qr_id": qr_id, "paytm_mid": mid, "paytm_order_id": order_id, "amount_paise": amount_paise,
        "type": qr_type, "status": "ACTIVE", "qr_data": data, "qr_image_url": None, "created_at": clock.ts(),
        "source": "local_mock"})
    return {"qrCodeId": qr_id, "qrData": data, "image": None, "orderId": order_id, "posId": pos_id,
            "amount": rupees(amount_paise), "type": qr_type}


def validate_vpa(conn: Connection, mid: str, vpa: str) -> dict:
    merchant(conn, mid)
    valid = bool(VPA_RE.match(vpa or "")) and "invalid" not in (vpa or "").lower()
    handle = vpa.split("@")[-1].lower() if valid else ""
    recurring = valid and handle not in {"upi", "apl"}
    name = None
    if valid:
        name = scalar(conn, "SELECT name FROM customers WHERE paytm_vpa = :v", v=vpa) or \
            scalar(conn, "SELECT name FROM distributors WHERE paytm_vpa = :v", v=vpa)
    return {"vpa": vpa, "valid": valid, "accountHolderName": name,
            "recurringDetails": {"pspSupportedRecurring": recurring, "bankSupportedRecurring": recurring}}


PAY_MODES = [
    ("UPI", "UPI", [{"channelCode": "UPI", "channelName": "UPI"}]),
    ("BALANCE", "Paytm Wallet", [{"channelCode": "BALANCE", "channelName": "Paytm Wallet"}]),
    ("DEBIT_CARD", "Debit Card", [{"channelCode": c, "channelName": c} for c in ("VISA", "MASTER", "RUPAY")]),
    ("CREDIT_CARD", "Credit Card", [{"channelCode": c, "channelName": c} for c in ("VISA", "MASTER", "AMEX", "RUPAY")]),
    ("NET_BANKING", "Net Banking", [{"channelCode": c, "channelName": n} for c, n in
                                    (("SBI", "State Bank of India"), ("HDFC", "HDFC Bank"), ("ICICI", "ICICI Bank"))]),
]


def payment_options(conn: Connection, mid: str, order_id: str | None) -> dict:
    m = merchant(conn, mid)
    if order_id:
        pending_order(conn, mid, order_id)
    return {"merchantDetails": {"mcc": "5411", "merchantVpa": f"{mid.lower()}@paytm", "merchantName": m["shop_name"]},
            "orderId": order_id, "merchantPayOption": {"paymentModes": [
                {"displayName": name, "paymentMode": mode, "isDisabled": {"status": "false"},
                 "payChannelOptions": channels} for mode, name, channels in PAY_MODES]}}


BINS = {"411111": ("HDFC Bank", "HDFC", "CREDIT_CARD", "VISA"), "512345": ("ICICI Bank", "ICIC", "CREDIT_CARD", "MASTER"),
        "607384": ("State Bank of India", "SBI", "DEBIT_CARD", "RUPAY"), "421653": ("Axis Bank", "UTIB", "DEBIT_CARD", "VISA"),
        "376211": ("American Express", "AMEX", "CREDIT_CARD", "AMEX")}


def bin_detail(conn: Connection, mid: str, bin_: str) -> dict:
    merchant(conn, mid)
    b = (bin_ or "")[:6]
    if not (b.isdigit() and len(b) == 6):
        raise PaytmError("F", "1001", "Invalid BIN")
    bank, code, mode, network = BINS.get(b) or (
        "Unknown Bank", "UNKN", "DEBIT_CARD", {"4": "VISA", "5": "MASTER", "6": "RUPAY", "3": "AMEX"}.get(b[0], "VISA"))
    return {"binDetail": {"bin": b, "issuingBank": bank, "issuingBankCode": code, "paymentMode": mode,
                          "channelName": network, "channelCode": network, "cnMin": "12", "cnMax": "19",
                          "cvvR": "true", "cvvL": "4" if network == "AMEX" else "3", "expR": "true",
                          "isIndian": "true", "isActive": "true"},
            "isHybridDisabled": False, "authModes": ["otp"], "hasLowSuccessRate": {"status": False}}


FEES = {"UPI": 0.0, "BALANCE": 0.0, "DEBIT_CARD": 0.4, "CREDIT_CARD": 1.8, "NET_BANKING": 1.2}


def pcf(conn: Connection, mid: str, amount_paise: int, methods: list[str]) -> dict:
    merchant(conn, mid)
    out = {}
    for mth in methods or list(FEES):
        pct = FEES.get(mth.upper(), 1.5)
        fee = round(amount_paise * pct / 100)
        tax = round(fee * 0.18)
        out[mth.upper()] = {"feeAmount": rupees(fee), "taxAmount": rupees(tax),
                            "totalConvenienceCharges": rupees(fee + tax),
                            "totalTransactionAmount": rupees(amount_paise + fee + tax),
                            "text": f"{pct}% + GST" if pct else "No convenience fee"}
    return {"consolidatedFee": out, "txnAmount": rupees(amount_paise)}


# ---------------------------------------------------------------- subscriptions

def sub_view(r: dict) -> dict:
    unit_n = (r["frequency"] or "1 MONTH").split()
    return {"subsId": r["paytm_subscription_id"], "status": r["status"], "custId": r["cust_id"],
            "customerName": r["customer_name"], "subscriptionAmount": rupees(r["amount_paise"]),
            "maxAmount": rupees(r["max_amount_paise"]), "frequency": unit_n[0],
            "frequencyUnit": unit_n[-1], "startDate": r["start_date"], "expiryDate": r["expiry_date"],
            "nextDueDate": r["next_due_date"], "createdDate": r["created_at"], "updatedDate": r["updated_at"]}


def sub_create(conn: Connection, mid: str, body: dict, amount_paise: int) -> dict:
    merchant(conn, mid)
    unit = (body.get("subscriptionFrequencyUnit") or "MONTH").upper()
    freq = str(body.get("subscriptionFrequency") or "1")
    start = (clock.parse_dt(body.get("subscriptionStartDate")) or clock.now()).date()
    step = {"DAY": timedelta(days=1), "WEEK": timedelta(weeks=1), "MONTH": timedelta(days=30),
            "YEAR": timedelta(days=365)}.get(unit, timedelta(days=30)) * int(freq)
    expiry = clock.parse_dt(body.get("subscriptionExpiryDate"))
    max_amt = body.get("subscriptionMaxAmount")
    sub_id = str(random.randrange(10**10, 10**11))
    now = clock.ts()
    r = insert(conn, "backup_paytm_subscriptions", {
        "paytm_subscription_id": sub_id, "paytm_mid": mid,
        "cust_id": (body.get("userInfo") or {}).get("custId"), "customer_name": (body.get("userInfo") or {}).get("name"),
        "amount_paise": amount_paise, "max_amount_paise": int(float(max_amt) * 100) if max_amt else amount_paise,
        "frequency": f"{freq} {unit}", "start_date": start.isoformat(),
        "expiry_date": expiry.date().isoformat() if expiry else (start + timedelta(days=365)).isoformat(),
        "status": "ACTIVE", "next_due_date": (start + step).isoformat(), "created_at": now, "updated_at": now,
        "source": "local_mock"})
    return {"subscriptionId": sub_id, "txnToken": uuid.uuid4().hex, "authenticated": False, **sub_view(r)}


def sub_get(conn: Connection, mid: str, subs_id) -> dict:
    merchant(conn, mid)
    r = one(conn, """SELECT * FROM backup_paytm_subscriptions WHERE paytm_subscription_id = :s
                     AND paytm_mid = :mid""", s=str(subs_id), mid=mid)
    if not r:
        raise PaytmError("FAILURE", "3009", "Subscription not found.")
    return r


def sub_set_status(conn: Connection, mid: str, subs_id, new_status: str) -> dict:
    r = sub_get(conn, mid, subs_id)
    allowed = {"CANCELLED": {"ACTIVE", "PAUSED"}, "PAUSED": {"ACTIVE"}, "ACTIVE": {"PAUSED"}}
    if r["status"] not in allowed[new_status]:
        raise PaytmError("FAILURE", "3010", f"Cannot move subscription from {r['status']} to {new_status}.")
    update(conn, "backup_paytm_subscriptions", {"id": r["id"]}, {"status": new_status, "updated_at": clock.ts()})
    return sub_view(sub_get(conn, mid, subs_id))
