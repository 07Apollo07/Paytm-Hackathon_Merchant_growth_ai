"""Paytm MCP server (mock): the 24 tools of https://www.paytmpayments.com/docs/mcp-server-overview .

Same tool names and purposes; each tool calls the Paytm API through paytm_client, so it works
against the local mock now and a real Paytm host later. Served over streamable HTTP at /mcp/paytm/.

Every tool takes an optional `mid`; without it the default merchant (Sunita's shop) is used.
Amounts are rupees. Dates are YYYY-MM-DD (or ISO datetimes). Tools return Paytm's response body.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Literal

from mcp.server.mcpserver import MCPServer

from . import clock, config, paytm_client as paytm
from .db import scalar, tx

mcp = MCPServer(
    name="paytm-payments-mock",
    instructions=(
        "Mock of the Paytm Payments MCP server for the Paytm Saakh demo. All data is synthetic and no real "
        "money moves. Amounts are in rupees. Omit `mid` to act for the default demo merchant "
        "(Sunita Patil, Patil Kirana Stores). Date ranges for order and refund lists are at most 30 days."),
)


def _mid(mid: str | None) -> str:
    if mid:
        return mid
    if config.PAYTM_DEFAULT_MID:
        return config.PAYTM_DEFAULT_MID
    with tx() as c:
        return scalar(c, "SELECT paytm_mid FROM merchants WHERE name = 'Sunita Patil'") or ""


def _range(from_date: str | None, to_date: str | None, default_days: int = 7) -> tuple[str, str]:
    to_d = to_date or clock.today().isoformat()
    from_d = from_date or (clock.parse_dt(to_d).date() - timedelta(days=default_days)).isoformat()
    return from_d, to_d


# =================================================================== Payments

@mcp.tool()
async def initiate_transaction(order_id: str, amount: float, customer_id: str = "CUST_001",
                               mid: str | None = None) -> dict:
    """Initiate a transaction and return the txnToken used by the other native APIs.
    Example: "Initiate a transaction of ₹500 for order ID ORD20260325001"."""
    return await paytm.initiate_transaction(_mid(mid), order_id, amount, customer_id)


@mcp.tool()
async def process_transaction(order_id: str, txn_token: str, payment_mode: str = "UPI",
                              payer_vpa: str | None = None, mid: str | None = None) -> dict:
    """Process the transaction with the payment mode given (UPI, BALANCE, DEBIT_CARD, CREDIT_CARD, NET_BANKING).
    Example: "Process payment for order ORD20260325001 using UPI"."""
    return await paytm.process_transaction(_mid(mid), order_id, txn_token, payment_mode.upper(), payer_vpa)


@mcp.tool()
async def fetch_order_status(order_id: str, mid: str | None = None) -> dict:
    """Fetch the transaction status for an order ID.
    Example: "What is the payment status for order ORD20260318002?"."""
    return await paytm.order_status(_mid(mid), order_id=order_id)


@mcp.tool()
async def fetch_order_by_transaction_id(txn_id: str, mid: str | None = None) -> dict:
    """Retrieve order details based on a Paytm transaction ID.
    Example: "Get order details for transaction ID TXN20260312004"."""
    return await paytm.order_status(_mid(mid), txn_id=txn_id)


@mcp.tool()
async def fetch_all_orders(from_date: str | None = None, to_date: str | None = None,
                           status: Literal["SUCCESS", "FAILED", "PENDING", "ALL"] = "ALL",
                           page: int = 1, page_size: int = 50, mid: str | None = None) -> dict:
    """List orders within a date range of at most 30 days (default: last 7 days), newest first.
    Returns order ID, amount, payment mode, status and timestamps, plus totalCount.
    Example: "List all orders from March 1 to March 15, 2026"."""
    f, t = _range(from_date, to_date)
    return await paytm.order_list(_mid(mid), f, t, status, page, page_size)


@mcp.tool()
async def export_orders_xlsx(from_date: str | None = None, to_date: str | None = None,
                             status: Literal["SUCCESS", "FAILED", "PENDING", "ALL"] = "ALL",
                             mid: str | None = None) -> dict:
    """Export order details for a date range (max 30 days) to an Excel file; returns fileUrl.
    Example: "Get order details for the last week in a file"."""
    f, t = _range(from_date, to_date)
    return await paytm.export_orders(_mid(mid), f, t, status)


@mcp.tool()
async def fetch_payment_options(order_id: str | None = None, txn_token: str | None = None,
                                mid: str | None = None) -> dict:
    """Fetch the payment options available for a transaction.
    Example: "What payment methods are available for this transaction?"."""
    return await paytm.payment_options(_mid(mid), order_id, txn_token)


@mcp.tool()
async def fetch_card_bin_details(bin: str, mid: str | None = None) -> dict:  # noqa: A002 (Paytm's name)
    """Check whether a card BIN (first 6 digits) is valid: issuing bank, network, credit/debit.
    Example: "Check if card BIN 411111 is a valid Visa credit card"."""
    return await paytm.bin_detail(_mid(mid), bin)


@mcp.tool()
async def fetch_payment_convenience_fee(amount: float, pay_methods: list[str] | None = None,
                                        mid: str | None = None) -> dict:
    """Fetch convenience charges for a transaction amount, per payment method
    (UPI, BALANCE, DEBIT_CARD, CREDIT_CARD, NET_BANKING; default all).
    Example: "What are the convenience charges for a ₹10,000 transaction?"."""
    return await paytm.pcf(_mid(mid), amount, pay_methods)


@mcp.tool()
async def validate_vpa(vpa: str, mid: str | None = None) -> dict:
    """Check whether a UPI VPA is valid and whether it supports subscription (recurring) payments.
    Example: "Check if merchant@paytm is a valid UPI VPA and supports subscription payments"."""
    return await paytm.validate_vpa(_mid(mid), vpa)


# =================================================================== Refunds

@mcp.tool()
async def initiate_refund(order_id: str, txn_id: str | None = None, amount: float | None = None,
                          ref_id: str | None = None, mid: str | None = None) -> dict:
    """Initiate a refund for a transaction. Omit amount for a full refund; omit txn_id to use the order's
    transaction. The refund starts PENDING; check it with fetch_refund_status.
    Example: "Initiate a full refund for order ID ORD20260315001"."""
    m = _mid(mid)
    if txn_id is None or amount is None:
        st = await paytm.order_status(m, order_id=order_id)
        if st.get("resultInfo", {}).get("resultStatus") != "TXN_SUCCESS":
            return st
        txn_id = txn_id or st["txnId"]
        if amount is None:
            amount = float(st["txnAmount"]) - float(st.get("refundAmt") or 0)
    ref_id = ref_id or f"REF{clock.now():%Y%m%d%H%M%S}{order_id[-6:]}"
    return await paytm.refund(m, order_id, txn_id, ref_id, amount)


@mcp.tool()
async def fetch_refund_status(order_id: str, ref_id: str, mid: str | None = None) -> dict:
    """Check the status of a previously initiated refund.
    Example: "What is the current status of refund REF123 for order ORD20260310005?"."""
    return await paytm.refund_status(_mid(mid), order_id, ref_id)


@mcp.tool()
async def fetch_refund_list(start_date: str | None = None, end_date: str | None = None, page: int = 1,
                            page_size: int = 50, mid: str | None = None) -> dict:
    """List refunds within a date range of at most 30 days (default: last 7 days).
    Example: "Show me all refunds processed in the last 7 days"."""
    f, t = _range(start_date, end_date)
    return await paytm.refund_list(_mid(mid), f, t, page, page_size)


# =================================================================== Settlements

@mcp.tool()
async def fetch_settlements_by_date(start_date: str | None = None, end_date: str | None = None, page: int = 1,
                                    page_size: int = 50, mid: str | None = None) -> dict:
    """Settlement summary lines (one per settlement: date, amount, transaction count, UTR) for a range of
    settled dates (default: last 7 days).
    Example: "Give me a settlement summary for April 1 to April 10"."""
    f, t = _range(start_date, end_date)
    return await paytm.settlement_list(_mid(mid), f, t, page, page_size)


@mcp.tool()
async def fetch_settlement_orders(start_date: str | None = None, end_date: str | None = None, page: int = 1,
                                  page_size: int = 50, mid: str | None = None) -> dict:
    """The settlement bill list: every transaction settled in a range of settled dates (default: last 7 days).
    Example: "Show me the settlement bills for the last 10 days"."""
    f, t = _range(start_date, end_date)
    return await paytm.settlement_orders(_mid(mid), f, t, page, page_size)


# =================================================================== Payment links

@mcp.tool()
async def create_payment_link(amount: float, customer_name: str | None = None, description: str = "Payment",
                              customer_mobile: str | None = None, customer_email: str | None = None,
                              expiry_date: str | None = None, send_sms: bool = False, send_email: bool = False,
                              mid: str | None = None) -> dict:
    """Create a fixed-amount payment link; returns linkId and the link URL.
    Example: "Create a payment link for Abhishek of 400 rupees for mobile recharge"."""
    return await paytm.link_create(_mid(mid), amount, customer_name, description, customer_mobile,
                                   customer_email, expiry_date, "FIXED", send_sms, send_email)


@mcp.tool()
async def fetch_payment_links(link_id: str | None = None, page: int = 1, page_size: int = 5,
                              mid: str | None = None) -> dict:
    """Fetch one payment link by ID, or the most recent links (status, amount, customer, created date).
    Example: "Fetch the details of last 5 payment links created"."""
    return await paytm.link_fetch(_mid(mid), link_id, page, page_size)


@mcp.tool()
async def update_payment_link(link_id: str, amount: float | None = None, description: str | None = None,
                              expiry_date: str | None = None, expire_in_hours: float | None = None,
                              mid: str | None = None) -> dict:
    """Update an active payment link's amount, description or expiry.
    Example: "Update payment link ID 902463145 to expire in 1 hour"."""
    if expire_in_hours is not None:
        expiry_date = clock.ts(clock.now() + timedelta(hours=expire_in_hours))
    fields = {"amount": paytm.amount(amount) if amount is not None else None, "linkDescription": description,
              "expiryDate": expiry_date}
    return await paytm.link_update(_mid(mid), link_id, **{k: v for k, v in fields.items() if v is not None})


@mcp.tool()
async def fetch_transactions_by_link_id(link_id: str, mid: str | None = None) -> dict:
    """Fetch the transactions made against a payment link.
    Example: "Share the transaction details for payment link ID 67890"."""
    return await paytm.link_transactions(_mid(mid), link_id)


# =================================================================== QR

@mcp.tool()
async def create_qr_code(amount: float | None = None, order_id: str | None = None, pos_id: str | None = None,
                         mid: str | None = None) -> dict:
    """Generate a UPI QR code. With an amount it is a dynamic QR tied to an order; returns qrData.
    Example: "Create a QR code for Rs.500 for order id 3432154"."""
    return await paytm.qr_create(_mid(mid), amount, order_id, pos_id)


# =================================================================== Subscriptions

@mcp.tool()
async def initiate_subscription(amount: float, customer_id: str, frequency_unit: Literal["DAY", "WEEK", "MONTH", "YEAR"]
                                = "MONTH", frequency: int = 1, start_date: str | None = None,
                                expiry_date: str | None = None, max_amount: float | None = None,
                                customer_name: str | None = None, order_id: str | None = None,
                                mid: str | None = None) -> dict:
    """Create a subscription (recurring collection) with amount, frequency and dates.
    Example: "Create a monthly subscription of ₹299 for customer xyz"."""
    order_id = order_id or f"SUB{clock.now():%Y%m%d%H%M%S}"
    return await paytm.subscription_create(_mid(mid), order_id, amount, customer_id, frequency_unit, frequency,
                                           start_date, expiry_date, max_amount, customer_name)


@mcp.tool()
async def fetch_subscription_status(subscription_id: str, mid: str | None = None) -> dict:
    """Status and details of a subscription.
    Example: "What is the status of subscription 007321123?"."""
    return await paytm.subscription_status(_mid(mid), subscription_id)


@mcp.tool()
async def cancel_subscription(subscription_id: str, mid: str | None = None) -> dict:
    """Cancel an existing subscription.
    Example: "Cancel subscription SUB000123"."""
    return await paytm.subscription_cancel(_mid(mid), subscription_id)


@mcp.tool()
async def update_subscription_status(subscription_id: str, status: Literal["PAUSE", "RESUME"],
                                     mid: str | None = None) -> dict:
    """Pause or resume a subscription.
    Example: "Pause subscription SUB000123 until next month"."""
    return await paytm.subscription_modify(_mid(mid), subscription_id, status)
