# Barcode Cart (stock-in + checkout) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stock comes in from a product photo or a distributor receipt, and goes out by scanning barcodes into a cart that the merchant or the checkout agent checks out.

**Architecture:** One code path records a sale (`engines.record_sale`), used by the Checkout button and by the checkout agent. The agent (LangChain ReAct, structured output) only decides payment mode, customer and warnings; code validates its plan and calls the same sale step. Stock-in from a product photo becomes a pending purchase bill reviewed on the existing bill-review screen.

**Tech Stack:** FastAPI + SQLAlchemy Core (SQLite), pytest; LangChain `create_agent` via `app/agents/runtime.py`; Next.js App Router + TypeScript + Tailwind + shadcn/ui; `@zxing/browser` (scanning), `bwip-js` (printing demo barcodes).

**Spec:** `docs/superpowers/specs/2026-11-29-barcode-cart-design.md`

## Global Constraints

- Backend owns the contract: every new model goes in `API/app/saakh/models.py`; `frontend/src/types/api.ts` mirrors it field for field.
- Money: INTEGER paise in the DB, rupee strings (`money()` → `"435.00"`) in the API. The frontend never adds up prices; totals come from `cart/price`.
- Zustand never computes or persists money: the cart store holds `{barcode, qty}` only.
- Every AI call goes through `app/agents/runtime.py` (`react` / `extract`) and has a non-AI path; every run logs an `agent_run` event.
- The agent never changes cart lines: sale lines are always the scanned cart.
- A Paytm checkout sale is recorded `PAID` with `paytm_order_id` / `paytm_txn_id` NULL (owner decision 1).
- Over-selling is allowed: stock floors at 0 and the gap is an `ADJUST` movement with `ref_type='manual'` (owner decision 2). `qty_on_hand` must always equal the SUM of the item's `stock_movements`.
- Unknown barcodes never reach a sale (`bill_items.stock_item_id` is NOT NULL).
- Khata from a sale: `khata_entries.source='sale'`, `bill_id` set; WhatsApp confirmation event only if the customer opted in.
- Strings in `frontend/i18n/en.json` (other languages fall back to English); `formatINR()` for display; DESIGN.md wins on UI.
- Keep docs current in the same task: `CLAUDE.md`, `API/README.md`, `frontend/README.md`, `API/app/agents/__init__.py`.
- Commit only when the user says so (CLAUDE.md). The commit steps below are "stage + show the user"; run `git commit` only if they asked. Work on a branch `feat/barcode-cart` off `main`.

## Review Focus

1. **Double submit.** A double tap on Checkout (or a retried agent call) must not record two sales → `SaleBody.cartId`; a second sale with the same `cartId` answers 409. Test in Task 1.
2. **Over-selling an item at 0 stock.** Sale recorded, stock 0, movements still sum to `qty_on_hand`. Test in Task 1.
3. **Agent names a customer from another shop or an invented id.** No sale; plan returned for the button. Test in Task 2.
4. **The camera keeps seeing the same barcode.** One sighting = one unit: ignore the same code for 1.5 s after a scan. Manual check in Task 5.
5. **Phone on plain `http://` LAN address.** `getUserMedia` is blocked off `localhost`/HTTPS; the screen must say so and the typed-barcode / pick-from-stock fallback must still work. Manual check in Task 5.

---

### Task 1: Cart pricing, customers list and the sale step (API)

**Files:**
- Modify: `API/app/saakh/models.py` (add models; add `barcode` to `StockItem`)
- Modify: `API/app/saakh/engines.py` (add `price_cart`, `record_sale`, `SaleError`)
- Modify: `API/app/saakh/routes.py` (3 endpoints; `barcode` in `stock()`)
- Test: `API/tests/test_checkout.py`
- Docs: `frontend/README.md` endpoint table, `API/README.md` (one line under `/api`)

**Interfaces:**
- Produces (models.py):
  - `StockItem.barcode: str | None` (from `stock_items.gs1_barcode`)
  - `CartLineIn {barcode: str (1..64), qty: int (1..500)}`; `CartPriceBody {lines: list[CartLineIn] (1..100)}`
  - `PricedLine {barcode, stockItemId: str|None, name: str|None, unit: str|None, qty: int, unitPrice: Money|None, lineTotal: Money|None, qtyOnHand: int|None, warning: Literal["unknown_barcode","stock_below_zero","low_stock_after_sale"]|None}`
  - `CartView {lines: list[PricedLine], total: Money, unknownBarcodes: list[str]}`
  - `PaymentMode = Literal["paytm_upi","cash","card","other_upi","khata"]`
  - `SaleLineIn {stockItemId: str, qty: int (1..500)}`; `SaleBody {cartId: str (8..64), lines: list[SaleLineIn] (1..100), paymentMode: PaymentMode, customerId: str|None = None, source: Literal["button","agent"] = "button"}`
  - `SoldItem {stockItemId, name, qtyOnHand: int, lowStock: bool}`; `SaleResult {billId, total: Money, items: list[SoldItem], warnings: list[Literal["stock_below_zero","low_stock_after_sale"]]}`
  - `CustomerSummary {id, name, optedIn: bool}`
- Produces (engines.py):
  - `price_cart(conn, shop_id: str, lines: list[tuple[str, int]]) -> dict` → `{"lines": [ {barcode, item: dict|None, qty, unit_paise, total_paise, warning} ], "total_paise": int, "unknown": list[str]}`; duplicate barcodes merge (qty summed, first-seen order).
  - `class SaleError(Exception)` with `.status: int` (409 duplicate cart, 422 bad input).
  - `record_sale(conn, shop: dict, cart_id: str, lines: list[tuple[str, int]], mode: str, customer_id: str | None, source: str) -> dict` → `{"bill_id", "total_paise", "items": [ {id, name, qty_on_hand, low} ], "warnings": [...]}`
- Produces (routes, under `/api`): `POST /merchants/{id}/cart/price` → `E[CartView]`; `POST /merchants/{id}/sales` → `E[SaleResult]`; `GET /merchants/{id}/customers` → `E[list[CustomerSummary]]` (sorted by name).

- [ ] **Step 1: Write the failing tests** in `API/tests/test_checkout.py`

```python
import uuid

def _stock(client):  # Sunita's items with barcodes
    return client.get("/api/merchants/sunita/stock").json()["data"]["items"]

def _onhand(client, item_id):
    return next(i["qtyOnHand"] for i in _stock(client) if i["id"] == item_id)

def test_stock_items_carry_barcodes(client):
    assert all(i["barcode"] for i in _stock(client))

def test_price_cart_merges_duplicates_and_flags_unknown(client):
    a = _stock(client)[0]
    r = client.post("/api/merchants/sunita/cart/price", json={"lines": [
        {"barcode": a["barcode"], "qty": 1}, {"barcode": a["barcode"], "qty": 2},
        {"barcode": "0000000000000", "qty": 1}]}).json()["data"]
    assert r["lines"][0]["qty"] == 3 and r["lines"][0]["stockItemId"] == a["id"]
    assert r["unknownBarcodes"] == ["0000000000000"] and r["lines"][1]["warning"] == "unknown_barcode"
    assert float(r["total"]) == float(r["lines"][0]["lineTotal"])

def test_cash_sale_moves_stock_and_writes_bill(client):
    a = _stock(client)[1]; before = _onhand(client, a["id"])
    r = client.post("/api/merchants/sunita/sales", json={"cartId": uuid.uuid4().hex, "paymentMode": "cash",
        "lines": [{"stockItemId": a["id"], "qty": 1}]})
    assert r.status_code == 200, r.text
    assert _onhand(client, a["id"]) == max(0, before - 1)

def test_same_cart_twice_is_rejected(client):
    a = _stock(client)[2]; body = {"cartId": "cart-dup-001", "paymentMode": "cash",
                                   "lines": [{"stockItemId": a["id"], "qty": 1}]}
    assert client.post("/api/merchants/sunita/sales", json=body).status_code == 200
    assert client.post("/api/merchants/sunita/sales", json=body).status_code == 409

def test_oversell_floors_at_zero_and_movements_balance(client):
    a = _stock(client)[3]; big = _onhand(client, a["id"]) + 5
    r = client.post("/api/merchants/sunita/sales", json={"cartId": uuid.uuid4().hex, "paymentMode": "cash",
        "lines": [{"stockItemId": a["id"], "qty": big}]}).json()["data"]
    assert "stock_below_zero" in r["warnings"] and _onhand(client, a["id"]) == 0
    # qty_on_hand == SUM(stock_movements): checked via the DB
    from app.db import scalar, tx
    with tx() as c:
        assert scalar(c, "SELECT SUM(qty) FROM stock_movements WHERE stock_item_id = :i", i=a["id"]) == 0

def test_khata_sale_needs_a_customer_and_creates_entry(client):
    a = _stock(client)[4]
    no_cust = {"cartId": uuid.uuid4().hex, "paymentMode": "khata", "lines": [{"stockItemId": a["id"], "qty": 1}]}
    assert client.post("/api/merchants/sunita/sales", json=no_cust).status_code == 422
    cust = client.get("/api/merchants/sunita/customers").json()["data"][0]
    r = client.post("/api/merchants/sunita/sales", json={**no_cust, "cartId": uuid.uuid4().hex,
                                                          "customerId": cust["id"]})
    assert r.status_code == 200
    names = [c["name"] for c in client.get("/api/merchants/sunita/khata").json()["data"]["customers"]]
    assert cust["name"] in names

def test_sale_rejects_item_from_another_shop(client):
    raju_item = client.get("/api/merchants/raju/stock").json()["data"]["items"][0]
    r = client.post("/api/merchants/sunita/sales", json={"cartId": uuid.uuid4().hex, "paymentMode": "cash",
        "lines": [{"stockItemId": raju_item["id"], "qty": 1}]})
    assert r.status_code == 422
```

- [ ] **Step 2: Run and see them fail**

Run (from `API/`): `.venv/Scripts/python -m pytest tests/test_checkout.py -q`
Expected: FAIL (`barcode` key missing, 404/405 on the new paths).

- [ ] **Step 3: Add the models** listed under Interfaces to `models.py` (a new `# ---- checkout` section after reorder) and `barcode: str | None` on `StockItem`; set it in `routes.stock()` from `s["gs1_barcode"]`.

- [ ] **Step 4: Implement `price_cart` and `record_sale` in `engines.py`.**
  - Price = `selling_price_paise`; warnings: `qty > qty_on_hand` → `stock_below_zero`, else `qty_on_hand - qty < reorder_level` → `low_stock_after_sale`.
  - `record_sale` order of checks: duplicate `cartId` (an `events` row `type='sale_recorded'` whose payload `cartId` matches, for this shop) → `SaleError(409)`; any item not in this shop → 422; `khata` without a customer of this shop → 422.
  - Writes in the caller's transaction: `bills` (status `CREDIT` for khata else `PAID`; Paytm ids NULL), `bill_items`, one `stock_movements` OUT per line (`qty=-q`, `ref_type='sale'`, `ref_id=bill_id`, `cost_at_movement_paise=unit_cost_paise`), then if stock would go negative an `ADJUST` (`ref_type='manual'`, `qty=+gap`) and `qty_on_hand=0`; khata → `khata_entries` (source `sale`, `bill_id`, due today+7, `whatsapp_sent_at` + `khata_confirmation_sent` event only if opted in); finally `event(c, shop_id, "app", "sale_recorded", {"cartId", "billId", "source", "lines": n})`.

- [ ] **Step 5: Add the three routes** to `routes.py` (section `# ==== checkout`), mapping `SaleError.status` to `HTTPException`. `customers` reads `customers` for the shop: `id, name, whatsapp_opt_in`.

- [ ] **Step 6: Run the tests**

Run: `.venv/Scripts/python -m pytest -q`
Expected: all pass (the 33 existing + 7 new).

- [ ] **Step 7: Docs + stage**
  Add the three endpoints to the endpoint table in `frontend/README.md`. `git add` the files; show the diff summary.

---

### Task 2: Checkout agent (ReAct, structured output)

**Files:**
- Create: `API/app/agents/checkout.py`
- Modify: `API/app/agents/routes.py` (endpoint), `API/app/agents/__init__.py` (roster + `AGENTS`), `API/app/saakh/models.py` (models)
- Test: `API/tests/test_agents.py` (append)
- Docs: `API/README.md` agents table, `CLAUDE.md` AI status line

**Interfaces:**
- Consumes: `engines.price_cart`, `engines.record_sale`, `engines.SaleError` (Task 1); `runtime.react(agent, schema, *, shop_id, system, question, tools, text_field, facts, tier, fallback) -> Run`.
- Produces (models.py): `CheckoutBody {cartId: str (8..64), lines: list[CartLineIn] (1..100), note: str|None (≤200), language: str|None}`; `CheckoutPlanOut {paymentMode: PaymentMode|None, customerId: str|None, customerName: str|None, warnings: list[Literal["unknown_barcode","stock_below_zero","low_stock_after_sale","customer_not_found","payment_unclear"]]}`; `CheckoutResult {plan: CheckoutPlanOut|None, sale: SaleResult|None, reply: AgentReply}`.
- Produces (checkout.py): `class CheckoutPlan(BaseModel)` exactly as the spec (`paymentMode`, `customerId`, `warnings`, `reply`); `async def checkout(merchant_id: str, cart_id: str, lines: list[tuple[str, int]], note: str | None, language: str | None) -> tuple[Run, CheckoutPlan | None, dict | None, str]` (run, validated plan, `record_sale` result or None, language).
- Produces (route): `POST /api/ai/merchants/{id}/checkout` → `E[CheckoutResult]`.

- [ ] **Step 1: Write the failing tests** (append to `test_agents.py`; reuse its `scripted` fixture and `ScriptedModel`)

```python
def _plan_call(**args):
    return AIMessage(content="", tool_calls=[{"name": "CheckoutPlan", "id": "p1", "args": args}])

def _cart(client):
    item = client.get("/api/merchants/sunita/stock").json()["data"]["items"][5]
    return item, [{"barcode": item["barcode"], "qty": 1}]

def test_checkout_agent_records_khata_sale(client, scripted):
    item, lines = _cart(client)
    cust = client.get("/api/merchants/sunita/customers").json()["data"][0]
    scripted(AIMessage(content="", tool_calls=[{"name": "find_customer", "args": {"name": cust["name"].split()[0]},
                                                "id": "f1"}]),
             _plan_call(paymentMode="khata", customerId=cust["id"], warnings=[],
                        reply=f"Added to {cust['name']}'s khata."))
    r = client.post("/api/ai/merchants/sunita/checkout", json={"cartId": "agent-cart-0001", "lines": lines,
                                                               "note": f"{cust['name'].split()[0]} udhaar"}).json()["data"]
    assert r["sale"] and r["plan"]["paymentMode"] == "khata" and r["reply"]["source"] == "ai"

def test_checkout_agent_with_foreign_customer_records_nothing(client, scripted):
    _, lines = _cart(client)
    scripted(_plan_call(paymentMode="khata", customerId="not-a-real-customer", warnings=[], reply="Done."))
    r = client.post("/api/ai/merchants/sunita/checkout", json={"cartId": "agent-cart-0002", "lines": lines,
                                                               "note": "udhaar"}).json()["data"]
    assert r["sale"] is None and "customer_not_found" in r["plan"]["warnings"]

def test_checkout_agent_never_sells_unknown_barcodes(client, scripted):
    _, lines = _cart(client)
    scripted(_plan_call(paymentMode="cash", customerId=None, warnings=[], reply="Cash, done."))
    r = client.post("/api/ai/merchants/sunita/checkout", json={"cartId": "agent-cart-0003",
        "lines": lines + [{"barcode": "0000000000000", "qty": 1}]}).json()["data"]
    assert r["sale"] is None and "unknown_barcode" in r["plan"]["warnings"]

def test_checkout_agent_off_records_nothing(client):
    _, lines = _cart(client)
    r = client.post("/api/ai/merchants/sunita/checkout", json={"cartId": "agent-cart-0004", "lines": lines}).json()["data"]
    assert r["sale"] is None and r["plan"] is None and r["reply"]["fallbackReason"] == "ai_off"
```

- [ ] **Step 2: Run and see them fail**

Run: `.venv/Scripts/python -m pytest tests/test_agents.py -q -k checkout`
Expected: FAIL (404 on `/checkout`).

- [ ] **Step 3: Implement `app/agents/checkout.py`.**
  - Tools built per call, bound to the shop (StructuredTool with args): `lookup_barcode(barcode: str) -> dict`, `stock_levels() -> list[dict]` (name, qtyOnHand, reorderLevel for the cart's items), `find_customer(name: str) -> list[dict]` (id, name, optedIn; case-insensitive first-name or full-name match).
  - Facts passed to `react`: the priced cart from `price_cart` (rupee strings via `money()`).
  - Rules after the plan, in this order: unknown barcodes in the cart → add `unknown_barcode`, no sale; `customerId` not a customer of this shop → set None, add `customer_not_found`, no sale; `khata` without customer → `customer_not_found`, no sale; `payment_unclear` or `customer_not_found` in warnings → no sale; else `record_sale(..., source="agent")` (a `SaleError` → no sale, plan returned). Copy stock warnings from the sale result into the plan.
  - `fallback=None` (the app shows its own text). `AGENT = "checkout_agent"`.

- [ ] **Step 4: Add the endpoint** to `agents/routes.py`; `customerName` in `CheckoutPlanOut` filled by code from the customer id.

- [ ] **Step 5: Run all tests**

Run: `.venv/Scripts/python -m pytest -q`
Expected: all pass.

- [ ] **Step 6: Docs + stage**
  `checkout_agent` row in `API/README.md` agents table ("ReAct, done"); roster line and `AGENTS` in `app/agents/__init__.py`; update the AI status bullet in `CLAUDE.md`. `git add`; show the summary.

---

### Task 3: Stock-in from a product photo

**Files:**
- Create: `API/app/agents/stock_photo.py`
- Modify: `API/app/agents/routes.py`, `API/app/agents/__init__.py`
- Test: `API/tests/test_agents.py` (append)
- Docs: `API/README.md` agents table

**Interfaces:**
- Consumes: `runtime.extract(agent, schema, *, shop_id, system, content, tier, validate) -> Run`; `BillPhotoBody`, `BillPhotoResult` (existing models).
- Produces: `class PhotoLine(BaseModel) {stockItemId: str, qty: int, confidence: float}`, `class StockPhotoRead(BaseModel) {lines: list[PhotoLine]}`; `async def read(merchant_id: str, image_b64: str, mime: str) -> tuple[Run, dict | None]` → `{"billId", "lines", "unclear"}` or None; route `POST /api/ai/merchants/{id}/stock-in/photo` → `E[BillPhotoResult]`, 503 with detail `"could not read the photo"` when None.

- [ ] **Step 1: Write the failing tests**

```python
def test_stock_photo_ai_off_is_503(client):
    r = client.post("/api/ai/merchants/sunita/stock-in/photo", json={"imageBase64": "aGVsbG8gcGhvdG8gb2YgZ29vZHM="})
    assert r.status_code == 503

def test_stock_photo_builds_pending_bill_from_known_items_only(client, scripted):
    items = client.get("/api/merchants/sunita/stock").json()["data"]["items"]
    scripted(AIMessage(content="", tool_calls=[{"name": "StockPhotoRead", "id": "s1", "args": {"lines": [
        {"stockItemId": items[0]["id"], "qty": 6, "confidence": 0.95},
        {"stockItemId": items[1]["id"], "qty": 2, "confidence": 0.4},
        {"stockItemId": "made-up-id", "qty": 3, "confidence": 0.9}]}}]))
    r = client.post("/api/ai/merchants/sunita/stock-in/photo", json={"imageBase64": "aGVsbG8gcGhvdG8gb2YgZ29vZHM="})
    body = r.json()["data"]
    assert r.status_code == 200 and body["lines"] == 2 and body["unclearLines"] == 1 and body["source"] == "ai"
    bill = client.get(f"/api/purchase-bills/{body['billId']}").json()["data"]
    assert not bill["reviewed"] and {l["qty"] for l in bill["lines"]} == {6, 2}
```

- [ ] **Step 2: Run and see them fail**

Run: `.venv/Scripts/python -m pytest tests/test_agents.py -q -k stock_photo`
Expected: FAIL (404).

- [ ] **Step 3: Implement `stock_photo.py`.** Content = text with the shop's stock list `[{id, name, unit}]` + the image (`data:` URL), `tier="vision"`. After `extract`: drop ids not in the shop and qty outside 1..500; none left → `(run, None)`. Insert a `purchase_bills` row (`pending_review`, no distributor, `bill_date` today, `extracted_items` = `{"source": "product_photo", "lines": [...]}`) and one `purchase_bill_items` per line with `rate_paise = unit_cost_paise`, `line_total_paise = qty * rate`, `unclear=1` + reason `"Please check the quantity"` when confidence < 0.7. `AGENT = "stock_photo_reader"`.

- [ ] **Step 4: Add the endpoint** (decode + 8 MB check as in `bill_photo`).

- [ ] **Step 5: Run all tests** — `.venv/Scripts/python -m pytest -q` → all pass.

- [ ] **Step 6: Docs + stage** — agents table row (`stock_photo_reader`, "structured output, done"), roster. `git add`.

---

### Task 4: Frontend contract and server actions

**Files:**
- Modify: `frontend/src/types/api.ts` (mirror Task 1–3 models + `StockItem.barcode`)
- Modify: `frontend/src/lib/api/client.ts` (add `apiPostData`)
- Modify: `frontend/src/lib/api/queries.ts` (add `getCustomers`)
- Modify: `frontend/src/lib/actions.ts` (5 actions)
- Modify: `frontend/next.config.ts` (`experimental.serverActions.bodySizeLimit: "8mb"`)

**Interfaces:**
- Produces:
  - `apiPostData<T>(path: string, body?: unknown): Promise<{ outcome: PostOutcome; data: T | null }>` (same status mapping as `apiPost`; `data` from the envelope when ok).
  - `getCustomers(): Promise<Envelope<CustomerSummary[]> | null>`
  - `type DataResult<T> = { ok: true; data: T } | { ok: false; error: "invalid" | "not_allowed" | "unavailable" }`
  - `priceCart(lines: CartLineIn[]): Promise<DataResult<CartView>>`
  - `checkoutSale(input: SaleBody): Promise<DataResult<SaleResult>>` (calls `refresh()` on success)
  - `agentCheckout(input: CheckoutBody): Promise<DataResult<CheckoutResult>>` (refresh when `sale` is set)
  - `stockInPhoto(formData: FormData): Promise<DataResult<BillPhotoResult>>` — fields `kind: "products" | "receipt"`, `photo: File`; ≤ 8 MB, `image/jpeg|png|webp`; `products` → `/ai/merchants/{id}/stock-in/photo`, `receipt` → `/ai/merchants/{id}/purchase-bills/photo`.

- [ ] **Step 1: Mirror the types** in `api.ts` (names identical to models.py).
- [ ] **Step 2: Add `apiPostData`, `getCustomers` and the actions**, validating input as the existing actions do (ids, integer qty 1..500, ≤100 lines, `cartId` 8..64 chars, note ≤200).
- [ ] **Step 3: Verify**

Run (from `frontend/`): `npx tsc --noEmit; npm run lint`
Expected: no errors.

- [ ] **Step 4: Stage** — `git add`; show the summary.

---

### Task 5: Checkout screen

**Files:**
- Create: `frontend/src/stores/cart.ts`
- Create: `frontend/src/components/saakh/checkout/barcode-scanner.tsx`
- Create: `frontend/src/components/saakh/checkout/checkout-cart.tsx`
- Create: `frontend/src/app/[lang]/app/(flow)/checkout/page.tsx`
- Modify: `frontend/src/app/[lang]/app/(tabs)/page.tsx` and `(tabs)/stock/page.tsx` (link "Checkout")
- Modify: `frontend/i18n/en.json` (`checkout.*` keys)
- Modify: `frontend/package.json` (`@zxing/browser`, `@zxing/library`)
- Docs: `frontend/README.md` routes, `CLAUDE.md` routes line

**Interfaces:**
- Consumes: `priceCart`, `checkoutSale`, `agentCheckout`, `getCustomers`, `getStock` (Task 4).
- Produces: `useCartStore` → `{ cartId: string; lines: {barcode: string; qty: number}[]; add(barcode): void; setQty(barcode, qty): void; remove(barcode): void; clear(): void }` (`clear` also makes a new `cartId` via `crypto.randomUUID()`); `<BarcodeScanner onCode={(code: string) => void} />`.

- [ ] **Step 1: Install** — `npm install @zxing/browser @zxing/library` (pin the installed versions in `package.json`).
- [ ] **Step 2: Cart store** as in Interfaces; no prices in it.
- [ ] **Step 3: `BarcodeScanner`** — `BrowserMultiFormatReader.decodeFromVideoDevice` on the rear camera, all formats from the spec; ignore the same code for 1.5 s after a read; stop the camera on unmount. When `navigator.mediaDevices` is missing (insecure origin) or permission is denied, render `t("checkout.cameraUnavailable")` instead of the viewfinder.
- [ ] **Step 4: `CheckoutCart`** — typed-barcode input and a "pick from stock" select (items from `getStock`, value = barcode) both call `add`; after every cart change call `priceCart` and render its lines, warnings and `total` with `formatINR`; unknown lines show a Remove button. Payment-mode control (cash, Paytm, card, other UPI, khata) + customer select when khata → **Checkout** (`checkoutSale` with `cartId`). Note field (reuse the khata entry's speech input pattern) → **Let Saakh check out** (`agentCheckout`). Both buttons disabled while a request is pending and while unknown barcodes remain. On a recorded sale: toast (agent `reply.text` or `t("checkout.saleRecorded")`), `clear()`. On an agent result with `sale: null`: show its warnings and keep the cart for the button.
- [ ] **Step 5: Page + links** — server page loads stock and customers, renders scanner + cart inside the flow layout; add a Checkout link on Home and Stock.
- [ ] **Step 6: Verify**

Run: `npx tsc --noEmit; npm run lint; npm run build`
Expected: no errors.
Manual (API on :8000, `npm run dev`): on `localhost`, scan a code from the demo sheet (Task 7) or type one → line appears priced; scanning the same code steadily adds 1, not many; Checkout cash → toast, Stock screen shows the lower count; agent checkout with note "Rahul udhaar" and AI off → message that Saakh couldn't check out, cart kept. Open the dev server via the LAN IP over `http://` → camera message shown, typed entry still works.

- [ ] **Step 7: Docs + stage** — routes in `frontend/README.md` and the CLAUDE.md routes line. `git add`.

---

### Task 6: Stock-in buttons (product photo or receipt)

**Files:**
- Create: `frontend/src/components/saakh/stock-in-buttons.tsx` (replaces `add-bill-button.tsx`; delete that file)
- Modify: `frontend/src/app/[lang]/app/(tabs)/stock/page.tsx`
- Modify: `frontend/i18n/en.json` (`stock.photoProducts`, `stock.photoReceipt`, `stock.photoUnreadable`, `stock.reading`)

**Interfaces:**
- Consumes: `stockInPhoto` (Task 4).

- [ ] **Step 1: Build `StockInButtons`** — two native file inputs (`accept="image/*" capture="environment"`), kind `products` and `receipt`; on pick, send `FormData` to `stockInPhoto`, show `stock.reading` while pending, then `router.push(`/${lang}/app/bills/${billId}`)`; on error toast `stock.photoUnreadable`.
- [ ] **Step 2: Swap it into the Stock page** and remove `AddBillButton`.
- [ ] **Step 3: Verify** — `npx tsc --noEmit; npm run lint`. Manual with AI off: receipt → opens the seeded pending bill; products → "couldn't read" toast.
- [ ] **Step 4: Stage** — `git add`.

---

### Task 7: Demo barcode sheet

**Files:**
- Create: `frontend/src/app/[lang]/app/(flow)/barcodes/page.tsx`
- Modify: `frontend/package.json` (`bwip-js`), `frontend/i18n/en.json` (`barcodes.*`)
- Docs: `frontend/README.md` routes

**Interfaces:**
- Consumes: `getStock()` (`StockItem.barcode`, Task 1).

- [ ] **Step 1: Install** — `npm install bwip-js` (pin).
- [ ] **Step 2: Page** — server component; for each stock item with a barcode render `bwipjs.toSVG({ bcid: "code128", text: barcode, includetext: true })` with the item name, in a print-friendly grid. **Code 128, not EAN-13:** the seed's 13-digit codes fail the EAN-13 check digit, so EAN-13 renderers and scanners reject them.
- [ ] **Step 3: Verify** — `npx tsc --noEmit; npm run lint; npm run build`; manual: the page shows every Sunita item; scanning one on the Checkout screen adds that item.
- [ ] **Step 4: Docs + stage** — route in `frontend/README.md`; mention the sheet under the Phase 2 bullet in CLAUDE.md known gaps (barcodes are fake; use the sheet). `git add`.
