"""Saakh API: every view answers with the contract shape, and the actions change what they should."""

from app.saakh import models as M

VIEWS = {
    "/api/merchants/sunita/home": M.HomeView, "/api/merchants/sunita/stock": M.StockView,
    "/api/merchants/sunita/khata": M.KhataView, "/api/merchants/sunita/reorder-draft": M.ReorderView,
    "/api/merchants/sunita/money": M.MoneyView, "/api/merchants/sunita/offers": M.OffersView,
    "/api/merchants/sunita/device": M.DeviceView, "/api/merchants/sunita/soundbox": M.SoundboxView,
    "/api/merchants/raju/whatsapp": M.WhatsAppView, "/api/console?days=30": M.ConsoleView,
}


def get(client, path):
    r = client.get(path)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "local_mock"
    return body["data"]


def test_every_view_matches_contract(client):
    for path, model in VIEWS.items():
        model.model_validate(get(client, path))


def test_demo_story_numbers(client):
    home = get(client, "/api/merchants/sunita/home")
    kinds = {b["kind"]: b for b in home["brief"]}
    assert kinds["khata"] == {"kind": "khata", "customers": 3, "amount": "2300.00"}
    assert kinds["festival"]["days"] == 18
    assert home["fakePaymentAlerts"][0]["amount"] == "340.00"
    assert home["cards"]["billToReview"]["flag"] == "price_rise"
    assert home["loan"] == {"status": "eligible", "upTo": "35000.00", "lendersChecked": 3, "offersMatched": 2,
                            "nextLevel": "60000.00", "meterPct": 58}

    offers = get(client, "/api/merchants/sunita/offers")
    aprs = [float(o["apr"]) for o in offers["offers"]]
    assert aprs == sorted(aprs)  # neutral order
    assert offers["unmatched"] == [{"lender": "Lender C",
                                    "reason": {"kind": "months_on_paytm", "need": 18, "have": 14}}]
    assert offers["nudge"]["extraPerDay"] == "200.00" and offers["nudge"]["targetUpTo"] == "60000.00"

    raju = get(client, "/api/merchants/raju/whatsapp")
    elig = raju["messages"][-1]["eligibility"]
    assert elig["status"] == "not_eligible_yet" and elig["reason"] == {"kind": "history_months", "have": 3, "need": 6}


def test_bill_review_and_confirm(client):
    bill_id = get(client, "/api/merchants/sunita/stock")["billsToReview"][0]["billId"]
    bill = get(client, f"/api/purchase-bills/{bill_id}")
    flags = {f["kind"]: f for f in bill["flags"]}
    assert flags["price_rise"]["deltaPerUnit"] == "7.00"
    assert flags["missed_scheme"]["missingQty"] == 4
    sugar = next(line for line in bill["lines"] if line["unclear"])
    before = {i["name"]: i["qtyOnHand"] for i in get(client, "/api/merchants/sunita/stock")["items"]}

    r = client.post(f"/api/purchase-bills/{bill_id}/confirm", json={"lines": {sugar["id"]: 5}})
    assert r.status_code == 200
    after = {i["name"]: i for i in get(client, "/api/merchants/sunita/stock")["items"]}
    assert after["Sugar, 5 kg"]["qtyOnHand"] == before["Sugar, 5 kg"] + 5 and after["Sugar, 5 kg"]["changed"]
    assert after["Sweets box, 500 g"]["qtyOnHand"] == before["Sweets box, 500 g"] + 24
    assert client.post(f"/api/purchase-bills/{bill_id}/confirm", json={}).status_code == 409


def test_khata_entry_reminder_and_link_payment(client):
    r = client.post("/api/merchants/sunita/khata/entries", json={"customerName": "Ganesh", "amount": 300,
                                                                 "source": "voice"})
    assert r.status_code == 200
    k = get(client, "/api/merchants/sunita/khata")
    assert k["totalOwed"] == "2600.00"
    draft = k["reminderDraft"]
    assert draft["customerName"] == "Meena Kulkarni" and "/paytm/links/" in draft["paymentLinkUrl"]

    assert client.post(f"/api/khata-entries/{draft['entryId']}/reminders").status_code == 200
    assert client.post(f"/api/khata-entries/{draft['entryId']}/reminders").status_code == 409  # once a week

    # Meena pays through the link -> the entry closes
    link_id = draft["paymentLinkUrl"].rsplit("/", 1)[-1]
    assert client.post("/paytm/sim/pay-link", json={"linkId": link_id}).json()["body"]["txnInfo"]["STATUS"] == \
        "TXN_SUCCESS"
    k2 = get(client, "/api/merchants/sunita/khata")
    assert k2["totalOwed"] == "1400.00"
    assert all(c["name"] != "Meena Kulkarni" for c in k2["customers"])


def test_other_actions(client):
    home = get(client, "/api/merchants/sunita/home")
    alert = home["fakePaymentAlerts"][0]["id"]
    assert client.post(f"/api/fake-payment-alerts/{alert}/acknowledge").status_code == 200
    assert get(client, "/api/merchants/sunita/home")["fakePaymentAlerts"] == []

    draft = get(client, "/api/merchants/sunita/reorder-draft")
    assert client.post(f"/api/reorder-drafts/{draft['draftId']}/send").status_code == 200
    assert get(client, "/api/merchants/sunita/reorder-draft")["status"] == "sent"

    assert client.post("/api/merchants/sunita/cash-sales", json={"amount": 50000}).status_code == 200
    assert get(client, "/api/merchants/sunita/money")["pnl"]["cashSalesIncluded"] == "50000.00"

    offer = get(client, "/api/merchants/sunita/offers")["offers"][0]
    assert client.post(f"/api/loan-offers/{offer['id']}/handoff").status_code == 200
    assert get(client, "/api/merchants/sunita/offers")["offers"][0]["status"] == "handed_off"

    assert client.post("/api/merchants/raju/eligibility-alerts").status_code == 200
    assert get(client, "/api/merchants/raju/whatsapp")["alertsOn"] is True
    assert client.get("/api/merchants/nobody/home").status_code == 404
