"""Paytm API mock: each API's happy path plus the important failures."""

from datetime import date, timedelta

from conftest import paytm

D = date(2026, 10, 21)


def status(body):
    return body["resultInfo"]["resultStatus"]


def test_unknown_mid_fails_like_paytm(client):
    b = paytm(client, "/v3/order/status", {"mid": "NOPE", "orderId": "X"})
    assert status(b) == "F" and b["resultInfo"]["resultMsg"] == "Invalid MID"


def test_payment_lifecycle(client, mid):
    oid = "TESTORD0001"
    b = paytm(client, "/theia/api/v1/initiateTransaction",
              {"mid": mid, "orderId": oid, "txnAmount": {"value": "450.00", "currency": "INR"},
               "userInfo": {"custId": "C1"}}, params={"mid": mid, "orderId": oid})
    assert status(b) == "S" and b["txnToken"]
    token = b["txnToken"]

    assert status(paytm(client, "/v3/order/status", {"mid": mid, "orderId": oid})) == "PENDING"

    bad = paytm(client, "/theia/api/v1/processTransaction", {"mid": mid, "orderId": oid, "paymentMode": "UPI"},
                head={"txnToken": "wrong"})
    assert status(bad) == "F"

    b = paytm(client, "/theia/api/v1/processTransaction",
              {"mid": mid, "orderId": oid, "paymentMode": "UPI", "payerAccount": "rahul@ptdemo"},
              head={"txnToken": token})
    assert b["txnInfo"]["STATUS"] == "TXN_SUCCESS" and b["txnInfo"]["TXNAMOUNT"] == "450.00"
    txn_id = b["txnInfo"]["TXNID"]

    s = paytm(client, "/v3/order/status", {"mid": mid, "orderId": oid})
    assert status(s) == "TXN_SUCCESS" and s["txnId"] == txn_id
    by_txn = paytm(client, "/v3/order/status", {"mid": mid, "txnId": txn_id})
    assert by_txn["orderId"] == oid

    again = paytm(client, "/theia/api/v1/initiateTransaction",
                  {"mid": mid, "orderId": oid, "txnAmount": {"value": "1"}})
    assert status(again) == "F"  # duplicate order id

    # refund: too much fails, partial succeeds, becomes SUCCESS later
    assert status(paytm(client, "/refund/apply", {"mid": mid, "orderId": oid, "txnId": txn_id, "refId": "R1",
                                                  "refundAmount": "500"})) == "TXN_FAILURE"
    r = paytm(client, "/refund/apply", {"mid": mid, "orderId": oid, "txnId": txn_id, "refId": "R2",
                                        "refundAmount": "100"})
    assert status(r) == "PENDING" and r["refundAmount"] == "100.00"
    rs = paytm(client, "/v2/refund/status", {"mid": mid, "orderId": oid, "refId": "R2"})
    assert status(rs) in ("PENDING", "TXN_SUCCESS")


def test_failed_payment(client, mid):
    oid = "TESTORDFAIL"
    tok = paytm(client, "/theia/api/v1/initiateTransaction",
                {"mid": mid, "orderId": oid, "txnAmount": {"value": "50"}})["txnToken"]
    b = paytm(client, "/theia/api/v1/processTransaction",
              {"mid": mid, "orderId": oid, "payerAccount": "fail@ptdemo"}, head={"txnToken": tok})
    assert b["txnInfo"]["STATUS"] == "TXN_FAILURE"
    assert status(paytm(client, "/v3/order/status", {"mid": mid, "orderId": oid})) == "TXN_FAILURE"


def test_order_list_and_range_limit(client, mid):
    b = paytm(client, "/merchant-passbook/search/list/order/v2",
              {"mid": mid, "fromDate": str(D - timedelta(days=1)), "toDate": str(D - timedelta(days=1)),
               "orderSearchStatus": "SUCCESS", "pageNumber": 1, "pageSize": 5})
    assert status(b) == "S" and b["totalCount"] > 10 and len(b["orders"]) == 5
    assert all(o["orderStatus"] == "SUCCESS" for o in b["orders"])
    too_long = paytm(client, "/merchant-passbook/search/list/order/v2",
                     {"mid": mid, "fromDate": "2026-01-01", "toDate": "2026-10-01"})
    assert status(too_long) == "F"


def test_settlements_match_seed(client, mid):
    b = paytm(client, "/merchant-settlement-service/settlement/list/v2",
              {"mid": mid, "startDate": str(D - timedelta(days=7)), "endDate": str(D)})
    assert status(b) == "S" and b["settlementList"]
    one = b["settlementList"][0]
    detail = paytm(client, "/merchant-settlement/SettlementOrderDetail",
                   {"mid": mid, "startDate": one["settledDate"], "endDate": one["settledDate"], "pageSize": 200})
    total = sum(float(t["txnAmount"]) for t in detail["settlementTransactionList"])
    assert detail["totalCount"] == one["txnCount"]
    assert abs(total - float(one["settledAmount"])) < 1e-6 or detail["totalCount"] > 200


def test_links_and_simulated_payment(client, mid):
    b = paytm(client, "/link/create", {"mid": mid, "linkType": "FIXED", "linkDescription": "Khata dues",
                                       "amount": "1200", "customerContact": {"customerName": "Meena Kulkarni"}})
    assert status(b) == "SUCCESS"
    link_id = b["linkId"]
    assert paytm(client, "/link/update", {"mid": mid, "linkId": link_id, "amount": "1150"})["amount"] == "1150.00"
    assert client.get(f"/paytm/links/{link_id}").status_code == 200

    paid = client.post("/paytm/sim/pay-link", json={"linkId": str(link_id), "payerVpa": "meena@ptdemo"}).json()
    assert paid["body"]["txnInfo"]["STATUS"] == "TXN_SUCCESS"
    tx = paytm(client, "/link/fetchTransaction", {"mid": mid, "linkId": link_id})
    assert tx["totalCount"] == 1 and tx["orders"][0]["txnAmount"] == "1150.00"
    f = paytm(client, "/link/fetch", {"mid": mid, "linkId": link_id})
    assert f["links"][0]["status"] == "COMPLETED"
    again = client.post("/paytm/sim/pay-link", json={"linkId": str(link_id)}).json()
    assert again["body"]["resultInfo"]["resultStatus"] == "FAILED"


def test_qr_vpa_options_bin_pcf(client, mid):
    q = paytm(client, "/paymentservices/qr/create", {"mid": mid, "orderId": "QRTEST1", "amount": "500",
                                                     "businessType": "UPI_QR_CODE"})
    assert q["qrData"].startswith("upi://pay") and "am=500.00" in q["qrData"]
    paid = client.post("/paytm/sim/pay-qr", json={"mid": mid, "orderId": "QRTEST1"}).json()
    assert paid["body"]["txnInfo"]["TXNAMOUNT"] == "500.00"

    assert paytm(client, "/theia/api/v1/vpa/validate", {"vpa": "shree.traders@ptdemo"},
                 params={"mid": mid})["valid"] is True
    assert paytm(client, "/theia/api/v1/vpa/validate", {"vpa": "not-a-vpa"}, params={"mid": mid})["valid"] is False
    assert paytm(client, "/theia/api/v2/fetchPaymentOptions", {"mid": mid})["merchantPayOption"]["paymentModes"]
    assert paytm(client, "/fetchBinDetail", {"bin": "411111"}, params={"mid": mid})["binDetail"]["channelName"] == "VISA"
    fee = paytm(client, "/theia/api/v1/fetchPcfDetails", {"txnAmount": {"value": "10000"},
                                                          "payMethods": [{"payMethod": "CREDIT_CARD"}]},
                params={"mid": mid})
    assert fee["consolidatedFee"]["CREDIT_CARD"]["feeAmount"] == "180.00"


def test_subscriptions(client, mid):
    s = paytm(client, "/subscription/create", {"mid": mid, "orderId": "SUBT1", "txnAmount": {"value": "299"},
                                               "subscriptionFrequencyUnit": "MONTH", "subscriptionFrequency": "1",
                                               "userInfo": {"custId": "xyz"}}, params={"mid": mid})
    sid = s["subscriptionId"]
    assert s["status"] == "ACTIVE"
    assert paytm(client, "/subscription/subscription/status/modify",
                 {"mid": mid, "subsId": sid, "status": "PAUSE"})["status"] == "PAUSED"
    assert paytm(client, "/subscription/subscription/status/modify",
                 {"mid": mid, "subsId": sid, "status": "RESUME"})["status"] == "ACTIVE"
    assert paytm(client, "/subscription/cancel", {"mid": mid, "subsId": sid})["status"] == "CANCELLED"
    assert status(paytm(client, "/subscription/cancel", {"mid": mid, "subsId": sid})) == "FAILURE"


def test_export_xlsx(client, mid):
    b = paytm(client, "/merchant-passbook/search/list/order/v2/export",
              {"mid": mid, "fromDate": str(D - timedelta(days=2)), "toDate": str(D - timedelta(days=1))})
    name = b["fileUrl"].rsplit("/", 1)[-1]
    r = client.get(f"/paytm/files/{name}")
    assert r.status_code == 200 and r.content[:2] == b"PK"
