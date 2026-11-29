"""Paytm MCP server: speaks MCP over streamable HTTP, lists all 24 tools, and tools hit the mock."""

import json

EXPECTED_TOOLS = {
    "initiate_transaction", "process_transaction", "fetch_order_status", "fetch_order_by_transaction_id",
    "fetch_all_orders", "export_orders_xlsx", "fetch_payment_options", "fetch_card_bin_details",
    "fetch_payment_convenience_fee", "validate_vpa", "initiate_refund", "fetch_refund_status", "fetch_refund_list",
    "fetch_settlements_by_date", "fetch_settlement_orders", "create_payment_link", "fetch_payment_links",
    "update_payment_link", "fetch_transactions_by_link_id", "create_qr_code", "initiate_subscription",
    "fetch_subscription_status", "cancel_subscription", "update_subscription_status",
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def rpc(client, method, params=None, id_=1):
    r = client.post("/mcp/paytm/", headers=HEADERS,
                    json={"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}})
    assert r.status_code == 200, r.text
    return r.json()


def call(client, name, args):
    res = rpc(client, "tools/call", {"name": name, "arguments": args})["result"]
    assert not res.get("isError"), res
    return res.get("structuredContent") or json.loads(res["content"][0]["text"])


def test_initialize_and_list_tools(client):
    init = rpc(client, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                      "clientInfo": {"name": "test", "version": "0"}})
    assert init["result"]["serverInfo"]["name"] == "paytm-payments-mock"
    tools = {t["name"] for t in rpc(client, "tools/list")["result"]["tools"]}
    assert tools == EXPECTED_TOOLS


def test_tools_end_to_end(client):
    orders = call(client, "fetch_all_orders", {"from_date": "2026-10-20", "to_date": "2026-10-20",
                                               "status": "SUCCESS", "page_size": 3})
    assert orders["resultInfo"]["resultStatus"] == "S" and len(orders["orders"]) == 3

    first = orders["orders"][0]
    st = call(client, "fetch_order_status", {"order_id": first["orderId"]})
    assert st["resultInfo"]["resultStatus"] == "TXN_SUCCESS"
    assert call(client, "fetch_order_by_transaction_id", {"txn_id": first["txnId"]})["orderId"] == first["orderId"]

    link = call(client, "create_payment_link", {"amount": 400, "customer_name": "Abhishek",
                                                "description": "Mobile recharge"})
    assert link["amount"] == "400.00"
    assert call(client, "update_payment_link", {"link_id": str(link["linkId"]), "expire_in_hours": 1})["isActive"]
    assert call(client, "fetch_payment_links", {"page_size": 5})["links"]

    tok = call(client, "initiate_transaction", {"order_id": "MCPORD1", "amount": 500})["txnToken"]
    paid = call(client, "process_transaction", {"order_id": "MCPORD1", "txn_token": tok})
    assert paid["txnInfo"]["STATUS"] == "TXN_SUCCESS"
    ref = call(client, "initiate_refund", {"order_id": "MCPORD1"})
    assert ref["resultInfo"]["resultStatus"] == "PENDING" and ref["refundAmount"] == "500.00"
    assert call(client, "fetch_refund_status", {"order_id": "MCPORD1", "ref_id": ref["refId"]})["refundAmount"] == "500.00"

    assert call(client, "fetch_settlements_by_date", {})["settlementList"]
    assert call(client, "validate_vpa", {"vpa": "merchant@paytm"})["valid"] is True
    assert "upi://pay" in call(client, "create_qr_code", {"amount": 500})["qrData"]
    sub = call(client, "initiate_subscription", {"amount": 299, "customer_id": "xyz"})
    assert call(client, "update_subscription_status", {"subscription_id": sub["subscriptionId"],
                                                       "status": "PAUSE"})["status"] == "PAUSED"
