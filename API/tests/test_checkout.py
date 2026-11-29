"""Checkout: cart pricing, the sale step (button and agent share it), customers list.

Sales change stock and khata, so these tests use a shop outside the demo story (not Sunita or Raju):
the story tests in test_saakh_api.py pin Sunita's numbers.
"""

import uuid

from app.db import scalar, tx


def other_shop(client) -> str:
    return next(m["merchantId"] for m in client.get("/api/merchants").json()["data"] if not m["alias"])


def _stock(client):
    return client.get(f"/api/merchants/{other_shop(client)}/stock").json()["data"]["items"]


def _onhand(client, item_id):
    return next(i["qtyOnHand"] for i in _stock(client) if i["id"] == item_id)


def test_stock_items_carry_barcodes(client):
    assert all(i["barcode"] for i in _stock(client))


def test_price_cart_merges_duplicates_and_flags_unknown(client):
    a = _stock(client)[0]
    r = client.post(f"/api/merchants/{other_shop(client)}/cart/price", json={"lines": [
        {"barcode": a["barcode"], "qty": 1}, {"barcode": a["barcode"], "qty": 2},
        {"barcode": "0000000000000", "qty": 1}]}).json()["data"]
    assert r["lines"][0]["qty"] == 3 and r["lines"][0]["stockItemId"] == a["id"]
    assert r["unknownBarcodes"] == ["0000000000000"] and r["lines"][1]["warning"] == "unknown_barcode"
    assert float(r["total"]) == float(r["lines"][0]["lineTotal"])


def test_cash_sale_moves_stock_and_writes_bill(client):
    a = _stock(client)[1]
    before = _onhand(client, a["id"])
    r = client.post(f"/api/merchants/{other_shop(client)}/sales", json={"cartId": uuid.uuid4().hex, "paymentMode": "cash",
                                                         "lines": [{"stockItemId": a["id"], "qty": 1}]})
    assert r.status_code == 200, r.text
    assert _onhand(client, a["id"]) == max(0, before - 1)
    with tx() as c:
        bill = r.json()["data"]["billId"]
        assert scalar(c, "SELECT status FROM bills WHERE id = :b", b=bill) == "PAID"
        assert scalar(c, "SELECT cost_at_movement_paise FROM stock_movements WHERE ref_id = :b AND type = 'OUT'",
                      b=bill) is not None


def test_same_cart_twice_is_rejected(client):
    a = _stock(client)[2]
    body = {"cartId": "cart-dup-001", "paymentMode": "cash", "lines": [{"stockItemId": a["id"], "qty": 1}]}
    assert client.post(f"/api/merchants/{other_shop(client)}/sales", json=body).status_code == 200
    assert client.post(f"/api/merchants/{other_shop(client)}/sales", json=body).status_code == 409


def test_oversell_floors_at_zero_and_movements_balance(client):
    a = _stock(client)[3]
    big = _onhand(client, a["id"]) + 5
    r = client.post(f"/api/merchants/{other_shop(client)}/sales", json={"cartId": uuid.uuid4().hex, "paymentMode": "cash",
                                                         "lines": [{"stockItemId": a["id"], "qty": big}]}).json()["data"]
    assert "stock_below_zero" in r["warnings"] and _onhand(client, a["id"]) == 0
    with tx() as c:  # qty_on_hand must equal SUM(stock_movements)
        assert scalar(c, "SELECT SUM(qty) FROM stock_movements WHERE stock_item_id = :i", i=a["id"]) == 0


def test_khata_sale_needs_a_customer_and_creates_entry(client):
    a = _stock(client)[4]
    no_cust = {"cartId": uuid.uuid4().hex, "paymentMode": "khata", "lines": [{"stockItemId": a["id"], "qty": 1}]}
    assert client.post(f"/api/merchants/{other_shop(client)}/sales", json=no_cust).status_code == 422
    cust = client.get(f"/api/merchants/{other_shop(client)}/customers").json()["data"][0]
    r = client.post(f"/api/merchants/{other_shop(client)}/sales", json={**no_cust, "cartId": uuid.uuid4().hex,
                                                          "customerId": cust["id"]})
    assert r.status_code == 200, r.text
    names = [c["name"] for c in client.get(f"/api/merchants/{other_shop(client)}/khata").json()["data"]["customers"]]
    assert cust["name"] in names


def test_sale_rejects_item_from_another_shop(client):
    raju_item = client.get("/api/merchants/raju/stock").json()["data"]["items"][0]
    r = client.post(f"/api/merchants/{other_shop(client)}/sales", json={"cartId": uuid.uuid4().hex, "paymentMode": "cash",
                                                         "lines": [{"stockItemId": raju_item["id"], "qty": 1}]})
    assert r.status_code == 422
