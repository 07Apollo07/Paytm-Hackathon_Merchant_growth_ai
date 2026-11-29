"""HTTP client for the Paytm APIs. The only way Saakh code and the Paytm MCP talk to Paytm.

PAYTM_BASE_URL=internal  -> calls this app's /paytm mock in-process (no network, no port needed)
PAYTM_BASE_URL=http://…  -> any host serving the same paths (this mock elsewhere, or Paytm later)

Every method returns the response `body` dict (with resultInfo), like Paytm's MCP tools do.
"""

from __future__ import annotations

from typing import Any

import httpx

from . import config

_internal_app = None


def use_internal_app(app) -> None:
    global _internal_app
    _internal_app = app


def _client() -> httpx.AsyncClient:
    if config.PAYTM_BASE_URL == "internal":
        if _internal_app is None:
            raise RuntimeError("Internal Paytm mock not registered; call use_internal_app(app) at startup")
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=_internal_app),
                                 base_url="http://paytm-mock/paytm", timeout=30)
    return httpx.AsyncClient(base_url=config.PAYTM_BASE_URL.rstrip("/"), timeout=30)


async def call(path: str, body: dict, head: dict | None = None, params: dict | None = None) -> dict:
    payload = {"head": {"signature": "not-verified-by-mock", **(head or {})},
               "body": {k: v for k, v in body.items() if v is not None}}
    async with _client() as c:
        r = await c.post(path, json=payload, params={k: v for k, v in (params or {}).items() if v})
    r.raise_for_status()
    return r.json().get("body", {})


def amount(rupees: float | int | str) -> str:
    return f"{float(rupees):.2f}"


# ---------------------------------------------------------------- payments

async def initiate_transaction(mid: str, order_id: str, amount_rupees, cust_id: str | None = None) -> dict:
    return await call("/theia/api/v1/initiateTransaction",
                      {"requestType": "Payment", "mid": mid, "orderId": order_id, "websiteName": "DEFAULT",
                       "txnAmount": {"value": amount(amount_rupees), "currency": "INR"},
                       "userInfo": {"custId": cust_id or "CUST_001"}},
                      params={"mid": mid, "orderId": order_id})


async def process_transaction(mid: str, order_id: str, txn_token: str, payment_mode: str = "UPI",
                              payer_account: str | None = None) -> dict:
    return await call("/theia/api/v1/processTransaction",
                      {"requestType": "NATIVE", "mid": mid, "orderId": order_id, "paymentMode": payment_mode,
                       "payerAccount": payer_account},
                      head={"txnToken": txn_token}, params={"mid": mid, "orderId": order_id})


async def order_status(mid: str, order_id: str | None = None, txn_id: str | None = None) -> dict:
    return await call("/v3/order/status", {"mid": mid, "orderId": order_id, "txnId": txn_id})


async def order_list(mid: str, from_date: str, to_date: str, status: str | None = None, page: int = 1,
                     page_size: int = 50, order_id: str | None = None, txn_id: str | None = None) -> dict:
    return await call("/merchant-passbook/search/list/order/v2",
                      {"mid": mid, "fromDate": from_date, "toDate": to_date, "orderSearchType": "TRANSACTION",
                       "orderSearchStatus": status, "pageNumber": page, "pageSize": page_size,
                       "orderId": order_id, "txnId": txn_id})


async def export_orders(mid: str, from_date: str, to_date: str, status: str | None = None) -> dict:
    return await call("/merchant-passbook/search/list/order/v2/export",
                      {"mid": mid, "fromDate": from_date, "toDate": to_date, "orderSearchStatus": status})


async def payment_options(mid: str, order_id: str | None = None, txn_token: str | None = None) -> dict:
    return await call("/theia/api/v2/fetchPaymentOptions", {"mid": mid, "orderId": order_id},
                      head={"txnToken": txn_token, "tokenType": "TXN_TOKEN"}, params={"mid": mid, "orderId": order_id})


async def bin_detail(mid: str, bin_: str) -> dict:
    return await call("/fetchBinDetail", {"mid": mid, "bin": bin_}, params={"mid": mid})


async def pcf(mid: str, amount_rupees, pay_methods: list[str] | None = None) -> dict:
    return await call("/theia/api/v1/fetchPcfDetails",
                      {"mid": mid, "txnAmount": {"value": amount(amount_rupees), "currency": "INR"},
                       "payMethods": [{"payMethod": p} for p in (pay_methods or [])]}, params={"mid": mid})


async def validate_vpa(mid: str, vpa: str) -> dict:
    return await call("/theia/api/v1/vpa/validate", {"mid": mid, "vpa": vpa}, params={"mid": mid})


# ---------------------------------------------------------------- refunds

async def refund(mid: str, order_id: str, txn_id: str, ref_id: str, amount_rupees) -> dict:
    return await call("/refund/apply", {"mid": mid, "txnType": "REFUND", "orderId": order_id, "txnId": txn_id,
                                        "refId": ref_id, "refundAmount": amount(amount_rupees)})


async def refund_status(mid: str, order_id: str, ref_id: str) -> dict:
    return await call("/v2/refund/status", {"mid": mid, "orderId": order_id, "refId": ref_id})


async def refund_list(mid: str, start_date: str, end_date: str, page: int = 1, page_size: int = 50) -> dict:
    return await call("/merchant-passbook/api/v1/refundList",
                      {"mid": mid, "startDate": start_date, "endDate": end_date, "pageNum": page,
                       "pageSize": page_size, "isSort": True})


# ---------------------------------------------------------------- settlements

async def settlement_list(mid: str, start_date: str, end_date: str, page: int = 1, page_size: int = 50) -> dict:
    return await call("/merchant-settlement-service/settlement/list/v2",
                      {"mid": mid, "startDate": start_date, "endDate": end_date, "pageNum": page,
                       "pageSize": page_size})


async def settlement_orders(mid: str, start_date: str, end_date: str, page: int = 1, page_size: int = 50) -> dict:
    return await call("/merchant-settlement/SettlementOrderDetail",
                      {"mid": mid, "startDate": start_date, "endDate": end_date, "pageNum": page,
                       "pageSize": page_size})


# ---------------------------------------------------------------- links

async def link_create(mid: str, amount_rupees, customer_name: str | None = None, description: str | None = None,
                      customer_mobile: str | None = None, customer_email: str | None = None,
                      expiry_date: str | None = None, link_type: str = "FIXED", send_sms: bool = False,
                      send_email: bool = False, link_name: str | None = None) -> dict:
    return await call("/link/create", {
        "mid": mid, "linkType": link_type, "linkName": link_name or "Payment",
        "linkDescription": description or "Payment", "amount": amount(amount_rupees),
        "customerContact": {"customerName": customer_name, "customerMobile": customer_mobile,
                            "customerEmail": customer_email},
        "expiryDate": expiry_date, "sendSms": send_sms, "sendEmail": send_email})


async def link_fetch(mid: str, link_id: str | None = None, page: int = 1, page_size: int = 10) -> dict:
    return await call("/link/fetch", {"mid": mid, "linkId": link_id, "pageNo": page, "pageSize": page_size})


async def link_update(mid: str, link_id: str, **fields: Any) -> dict:
    return await call("/link/update", {"mid": mid, "linkId": link_id, **fields})


async def link_expire(mid: str, link_id: str) -> dict:
    return await call("/link/expire", {"mid": mid, "linkId": link_id})


async def link_transactions(mid: str, link_id: str) -> dict:
    return await call("/link/fetchTransaction", {"mid": mid, "linkId": link_id})


# ---------------------------------------------------------------- QR

async def qr_create(mid: str, amount_rupees=None, order_id: str | None = None, pos_id: str | None = None) -> dict:
    return await call("/paymentservices/qr/create",
                      {"mid": mid, "orderId": order_id, "businessType": "UPI_QR_CODE", "posId": pos_id,
                       "amount": amount(amount_rupees) if amount_rupees not in (None, "") else None})


# ---------------------------------------------------------------- subscriptions

async def subscription_create(mid: str, order_id: str, amount_rupees, cust_id: str, frequency_unit: str = "MONTH",
                              frequency: int = 1, start_date: str | None = None, expiry_date: str | None = None,
                              max_amount_rupees=None, customer_name: str | None = None) -> dict:
    return await call("/subscription/create", {
        "requestType": "NATIVE_SUBSCRIPTION", "mid": mid, "orderId": order_id,
        "txnAmount": {"value": amount(amount_rupees), "currency": "INR"},
        "subscriptionAmountType": "FIX" if max_amount_rupees in (None, "") else "VARIABLE",
        "subscriptionMaxAmount": amount(max_amount_rupees) if max_amount_rupees not in (None, "") else None,
        "subscriptionFrequencyUnit": frequency_unit, "subscriptionFrequency": str(frequency),
        "subscriptionStartDate": start_date, "subscriptionExpiryDate": expiry_date,
        "userInfo": {"custId": cust_id, "name": customer_name}}, params={"mid": mid, "orderId": order_id})


async def subscription_status(mid: str, subs_id: str) -> dict:
    return await call("/subscription/checkStatus", {"mid": mid, "subsId": subs_id})


async def subscription_cancel(mid: str, subs_id: str) -> dict:
    return await call("/subscription/cancel", {"mid": mid, "subsId": subs_id})


async def subscription_modify(mid: str, subs_id: str, status: str) -> dict:
    return await call("/subscription/subscription/status/modify", {"mid": mid, "subsId": subs_id, "status": status})
