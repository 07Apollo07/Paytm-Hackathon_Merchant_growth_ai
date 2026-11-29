"""Agents: guardrails, fallbacks with AI off, and a fake model to prove the guardrail drops invented numbers."""

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.agents import guard, khata, llm

# ---------------------------------------------------------------- guardrail


def test_numbers_in_reads_indian_grouping_and_scripts():
    assert guard.numbers_in("₹1,25,000 and ₹2,300.50") == [125000, 2300.5]
    assert guard.numbers_in("राहुल ४५० उधार") == [450]


def test_invented_number_is_caught_and_code_numbers_pass():
    allowed = guard.allowed_numbers({"amount": "2300.00", "customers": 3, "brief": [{"changePct": 12}]})
    assert guard.invented_numbers("3 customers owe ₹2,300; sales up 12%", allowed) == []
    assert guard.invented_numbers("You can borrow ₹50,000", allowed) == [50000]


def test_honest_rounding_allowed():
    assert guard.invented_numbers("about ₹68,000", guard.allowed_numbers({"total": "68380.00"})) == []


def test_banned_phrases():
    assert guard.banned_phrases("This is the recommended loan") == ["recommends an offer"]
    assert guard.banned_phrases("Your application was rejected") != []
    assert guard.banned_phrases("Not eligible yet") == []


def test_rule_parse_khata():
    name, amount = khata.rule_parse("Meena Kulkarni 300 rupees udhaar", ["Meena Kulkarni", "Arif Shaikh"])
    assert (name, amount) == ("Meena Kulkarni", 300)
    assert khata.rule_parse("Arif bhai ko ₹1,200 udhaar", ["Meena Kulkarni", "Arif Shaikh"]) == ("Arif Shaikh", 1200)


# ---------------------------------------------------------------- AI off: every endpoint still answers


def test_status_ai_off(client):
    s = client.get("/api/ai/status").json()["data"]
    assert s["enabled"] is False and s["reachable"] is None and "money_coach" in s["agents"]


def test_brief_falls_back_to_client_template(client):
    r = client.get("/api/ai/merchants/sunita/brief").json()["data"]
    assert r == {**r, "text": None, "source": "template", "fallbackReason": "ai_off", "agent": "brief_narrator"}


def test_ask_falls_back_to_rule_reply(client):
    r = client.post("/api/ai/merchants/raju/ask", json={"question": "Can I get a loan?"}).json()["data"]
    assert r["reply"]["source"] == "template" and r["reply"]["text"].startswith("Not eligible yet")
    assert r["topic"] is None and r["toolsUsed"] == []


def test_khata_parse_without_ai(client):
    r = client.post("/api/ai/merchants/sunita/khata/parse", json={"transcript": "Rahul 450 udhaar"}).json()["data"]
    assert r["amount"] == 450 and r["customerName"].startswith("Rahul") and r["source"] == "template"


def test_device_doctor_walks_steps_then_raises_ticket(client):
    first = client.post("/api/ai/merchants/sunita/device/doctor", json={}).json()["data"]
    steps = client.get("/api/merchants/sunita/device").json()["data"]["fixSteps"]
    assert first["nextStep"] == (steps[0] if steps else None)
    if steps:
        last = client.post("/api/ai/merchants/sunita/device/doctor", json={"triedSteps": steps}).json()["data"]
        assert last["nextStep"] is None and last["ticketId"]


def test_bill_photo_falls_back_to_saved_bill(client):
    r = client.post("/api/ai/merchants/sunita/purchase-bills/photo",
                    json={"imageBase64": "aGVsbG8gYmlsbCBwaG90bw==", "mimeType": "image/jpeg"})
    body = r.json()["data"]
    assert r.status_code == 200 and body["source"] == "template" and body["lines"] > 0
    assert client.get(f"/api/purchase-bills/{body['billId']}").status_code == 200


def test_bill_photo_rejects_bad_base64(client):
    r = client.post("/api/ai/merchants/sunita/purchase-bills/photo", json={"imageBase64": "not base64 at all!!"})
    assert r.status_code == 422


# ---------------------------------------------------------------- fake model: guardrail in action


@pytest.fixture
def fake_model(monkeypatch):
    def use(*replies: str):
        msgs = iter([AIMessage(content=t) for t in replies])
        monkeypatch.setattr(llm, "enabled", lambda: True)
        monkeypatch.setattr(llm, "chat_model", lambda *a, **k: GenericFakeChatModel(messages=msgs))
    return use


def test_guardrail_drops_invented_rupees(client, fake_model):
    fake_model("Namaste Sunita ji, you can easily borrow ₹9,99,999 today!")
    r = client.get("/api/ai/merchants/sunita/brief").json()["data"]
    assert r["source"] == "template" and r["fallbackReason"] == "guardrail" and r["text"] is None
    safety = client.get("/api/console").json()["data"]["safety"]
    assert safety["guardrailActions"] >= 1 and safety["inventedNumbersCaught"] >= 1
    assert any("999999" in e["text"] for e in safety["events"])


def test_clean_reply_passes(client, fake_model):
    fake_model("Namaste Sunita ji. Diwali is coming, your festival stock draft is ready to check.")
    r = client.get("/api/ai/merchants/sunita/brief", params={"language": "en"}).json()["data"]
    assert r["source"] == "ai" and r["text"].startswith("Namaste")


# ---------------------------------------------------------------- Money Coach: ReAct + Paytm MCP + structured output


class ScriptedModel(GenericFakeChatModel):
    """Plays back AIMessages (tool calls included); accepts bind_tools like a real chat model."""
    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture
def scripted(monkeypatch):
    def use(*messages: AIMessage):
        it = iter(messages)
        monkeypatch.setattr(llm, "enabled", lambda: True)
        monkeypatch.setattr(llm, "chat_model", lambda *a, **k: ScriptedModel(messages=it))
    return use


def _settled(client) -> str:
    from test_paytm_mcp import call
    return call(client, "fetch_settlements_by_date", {})["settlementList"][0]["settledAmount"]


def _coach_script(answer: str):
    return (AIMessage(content="", tool_calls=[{"name": "fetch_settlements_by_date", "args": {}, "id": "t1"}]),
            AIMessage(content="", tool_calls=[{"name": "CoachAnswer", "id": "t2", "args": {
                "answer": answer, "topic": "settlement", "screen": "money"}}]))


def test_coach_react_uses_paytm_mcp_and_returns_structured_answer(client, scripted):
    amount = _settled(client)
    scripted(*_coach_script(f"Sunita ji, ₹{amount} reached your bank in the last settlement."))
    r = client.post("/api/ai/merchants/sunita/ask", json={"question": "Did my money settle?"}).json()["data"]
    assert r["reply"]["source"] == "ai", r
    assert r["topic"] == "settlement" and r["screen"] == "money"
    assert r["toolsUsed"] == ["fetch_settlements_by_date"]


def test_coach_guardrail_rejects_number_not_in_tool_results(client, scripted):
    scripted(*_coach_script("Sunita ji, ₹7,77,777 settled today."))
    r = client.post("/api/ai/merchants/sunita/ask", json={"question": "Did my money settle?"}).json()["data"]
    assert r["reply"]["source"] == "template" and r["reply"]["fallbackReason"] == "guardrail"
    assert r["topic"] is None and r["toolsUsed"] == ["fetch_settlements_by_date"]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_paytm_mcp_tools_hide_mid_and_are_read_only(client):
    from app.agents.mcp_tools import READ_ONLY, paytm_tools
    async with paytm_tools("ANY_MID") as ts:
        names = {t.name for t in ts}
        assert names == READ_ONLY and "initiate_refund" not in names
        assert all("mid" not in t.args for t in ts)


# ---------------------------------------------------------------- Checkout agent (non-story shop: it records sales)


def _other(client) -> str:
    return next(m["merchantId"] for m in client.get("/api/merchants").json()["data"] if not m["alias"])


def _plan_call(**args):
    return AIMessage(content="", tool_calls=[{"name": "CheckoutPlan", "id": "p1", "args": args}])


def _cart(client):
    item = client.get(f"/api/merchants/{_other(client)}/stock").json()["data"]["items"][5]
    return item, [{"barcode": item["barcode"], "qty": 1}]


def test_checkout_agent_records_khata_sale(client, scripted):
    _, lines = _cart(client)
    cust = client.get(f"/api/merchants/{_other(client)}/customers").json()["data"][0]
    first = cust["name"].split()[0]
    scripted(AIMessage(content="", tool_calls=[{"name": "find_customer", "args": {"name": first}, "id": "f1"}]),
             _plan_call(paymentMode="khata", customerId=cust["id"], warnings=[],
                        reply=f"Added to {cust['name']}'s khata."))
    r = client.post(f"/api/ai/merchants/{_other(client)}/checkout",
                    json={"cartId": "agent-cart-0001", "lines": lines, "note": f"{first} udhaar"}).json()["data"]
    assert r["sale"] and r["plan"]["paymentMode"] == "khata" and r["reply"]["source"] == "ai", r
    assert r["plan"]["customerName"] == cust["name"]


def test_checkout_agent_with_foreign_customer_records_nothing(client, scripted):
    _, lines = _cart(client)
    scripted(_plan_call(paymentMode="khata", customerId="not-a-real-customer", warnings=[], reply="Done."))
    r = client.post(f"/api/ai/merchants/{_other(client)}/checkout",
                    json={"cartId": "agent-cart-0002", "lines": lines, "note": "udhaar"}).json()["data"]
    assert r["sale"] is None and "customer_not_found" in r["plan"]["warnings"]


def test_checkout_agent_never_sells_unknown_barcodes(client, scripted):
    _, lines = _cart(client)
    scripted(_plan_call(paymentMode="cash", customerId=None, warnings=[], reply="Cash, done."))
    r = client.post(f"/api/ai/merchants/{_other(client)}/checkout", json={
        "cartId": "agent-cart-0003", "lines": lines + [{"barcode": "0000000000000", "qty": 1}]}).json()["data"]
    assert r["sale"] is None and "unknown_barcode" in r["plan"]["warnings"]


def test_checkout_agent_off_records_nothing(client):
    _, lines = _cart(client)
    r = client.post(f"/api/ai/merchants/{_other(client)}/checkout",
                    json={"cartId": "agent-cart-0004", "lines": lines}).json()["data"]
    assert r["sale"] is None and r["plan"] is None and r["reply"]["fallbackReason"] == "ai_off"


# ---------------------------------------------------------------- Stock-in from a product photo (non-story shop)

PHOTO = "aGVsbG8gcGhvdG8gb2YgZ29vZHM="


def test_stock_photo_ai_off_is_503(client):
    r = client.post(f"/api/ai/merchants/{_other(client)}/stock-in/photo", json={"imageBase64": PHOTO})
    assert r.status_code == 503


def test_stock_photo_builds_pending_bill_from_known_items_only(client, scripted):
    items = client.get(f"/api/merchants/{_other(client)}/stock").json()["data"]["items"]
    scripted(AIMessage(content="", tool_calls=[{"name": "StockPhotoRead", "id": "s1", "args": {"lines": [
        {"stockItemId": items[0]["id"], "qty": 6, "confidence": 0.95},
        {"stockItemId": items[1]["id"], "qty": 2, "confidence": 0.4},
        {"stockItemId": "made-up-id", "qty": 3, "confidence": 0.9}]}}]))
    r = client.post(f"/api/ai/merchants/{_other(client)}/stock-in/photo", json={"imageBase64": PHOTO})
    body = r.json()["data"]
    assert r.status_code == 200 and body["lines"] == 2 and body["unclearLines"] == 1 and body["source"] == "ai"
    bill = client.get(f"/api/purchase-bills/{body['billId']}").json()["data"]
    assert not bill["reviewed"] and {ln["qty"] for ln in bill["lines"]} == {6, 2}


def test_bill_reader_matches_pack_size():
    from app.agents.bill import _match
    items = [{"name": "Sugar, 1 kg"}, {"name": "Sugar, 5 kg"}, {"name": "Glucose biscuits"},
             {"name": "Biscuits, family pack"}]
    assert _match("Sugar, 5 kg", items)["name"] == "Sugar, 5 kg"
    assert _match("SUGAR 5KG", items) is not None
    assert _match("Biscuits family pack", items)["name"] == "Biscuits, family pack"
