# Barcode cart: stock-in and checkout — design

Date: 2026-11-29 · Status: owner decisions in; waiting for approval

## Why

The shopkeeper's stock should stay right without them typing it in. Goods coming in and goods going out
both become a **cart**, and the cart is what moves stock. This turns the Phase 1 inventory module into
something the merchant actually uses at the counter, and gives the demo an agent moment at checkout.
"AI proposes, rules decide" still holds: the agent never writes quantities or prices into the books.

## What the merchant does

**Stock-in (a delivery arrives).** On the Stock screen the merchant either photographs the **products**
or the **distributor's receipt**. The model reads it and builds a stock-in cart. The merchant checks the
lines (fixing quantities if needed) and taps **Add to stock**. Stock goes up only then.

**Checkout (a customer at the counter).** On a new Checkout screen the merchant scans each item. Each
scan adds the item to the cart (scanning again adds one more). The cart shows each line's price and
the total (all from code). Then either:

- **Agent checks out:** the merchant optionally says or types a note ("Rahul, udhaar" / "cash") and taps
  **Let Saakh check out**. The checkout agent prepares the checkout, code checks it and records the sale.
- **Merchant checks out:** picks the payment mode (and the customer, for khata) and taps **Checkout**.
  Same sale, no AI.

Either way: one sale is recorded and each item's stock goes down. The low-stock list and khata update at
once; the P&L shows the sale from the next day (it covers the last 30 days up to yesterday).

```
Checkout                         ₹ total from code
┌──────────────────────────────┐
│  [ camera viewfinder ]       │
├──────────────────────────────┤
│ Toor dal, 1 kg     ×2  ₹270  │
│ Sunflower oil, 1 L ×1  ₹165  │
│ ? 8901234567890  (not in your stock)
├──────────────────────────────┤
│ Total               ₹435     │
│ Note: [ Rahul, udhaar   🎤 ] │
│ [ Let Saakh check out ]      │
│ [ Checkout ▸ Cash | Paytm | Khata ] │
└──────────────────────────────┘
```

## Goals

1. Stock-in from a product photo or a distributor receipt, confirmed by the merchant.
2. Checkout by scanning barcodes into a cart, finished by the agent or by a button.
3. One code path writes stock and sales, shared by the button and the agent.
4. Supported formats: UPC-A, UPC-E, EAN-13, EAN-8, Code 128, Code 39, Code 93, Codabar, ITF, QR Code,
   Data Matrix, Aztec, PDF417.
5. Works with AI off: scanning, cart pricing and button checkout need no model. Stock-in by receipt
   falls back to the bill waiting for review (as today); stock-in by product photo says it couldn't read
   the photo and offers the receipt path.

## Non-goals

- Products the shop doesn't stock yet (no product catalogue lookup, no creating stock items from a scan).
- Real barcodes: the seed's barcodes are random 13-digit numbers per shop and stay that way. The demo
  scans barcodes printed from the seed.
- Reading batch/expiry from GS1 DataMatrix (a later step for the expiry feature).
- Production-grade scanning (iPhone quirks, low light, offline). This is for the demo.
- Taking payment. Saakh records how the customer paid; it never collects or moves money.

## Anti-goals (fail even if it "works")

- The agent changes a quantity, a price, or adds an item the merchant didn't scan.
- Stock changes from a photo or receipt before the merchant taps Add to stock.
- Any rupee figure in the agent's reply that code didn't produce.
- The button and the agent produce different records for the same cart.

## Constraints (from the project)

- Backend owns the contract (`app/saakh/models.py`); frontend mirrors it in `src/types/api.ts`.
- Money is paise in the DB, rupee strings in the API; Zustand never computes or persists money (the cart
  store holds barcodes and quantities only; prices and totals come from the API).
- Every AI call goes through LiteLLM (`app/agents/llm.py`) with a non-AI fallback, logged as `agent_run`.
- Agents follow decision 11: LangChain `create_agent`, structured output, read-only tools, `mid` fixed.
- Sales use the existing tables: `bills`, `bill_items`, `stock_movements` (type OUT, ref_type `sale`),
  `khata_entries` (source `sale`) — the same shape the seeder writes. Stock-in uses `purchase_bills`
  (`pending_review` → `confirmed`) and the existing confirm endpoint.
- Khata rules stay: WhatsApp confirmation only to opted-in customers.

## Approaches considered

- **A. Code commits, the agent prepares (picked).** One sale step in code; the button calls it directly;
  the agent returns a structured checkout plan that code validates and passes to the same step.
  Trade-off: the agent can only do what the plan allows.
- **B. The agent commits** through a "record sale" tool. More agentic on stage, but the model writes the
  books itself, which breaks "rules decide" and the guardrail model. Rejected.
- **C. No checkout agent.** Button only; AI only at stock-in. Safest, but loses the moment where the agent
  handles the messy parts (unknown barcode, stock going negative, khata customer). Rejected.

## Design

### Stock-in: one cart, two inputs

Both inputs produce a **pending purchase bill** and open the existing bill-review screen
(`/{lang}/app/bills/[billId]`), whose Confirm already moves stock in.

- **Receipt** → existing `bill_reader` (`POST /api/ai/merchants/{id}/purchase-bills/photo`), unchanged
  apart from being reworked to the decision-11 pattern later.
- **Product photo** → new `stock_photo_reader` agent (`POST /api/ai/merchants/{id}/stock-in/photo`). The
  model gets the photo and the shop's stock list (id, name, unit) and returns structured output:
  `[{stockItemId, qty, confidence}]`. Rules: drop any id not in the list; quantities 1–500; rate = the
  item's last `unit_cost_paise`; low confidence → line marked unclear; no distributor, no bill number.
  Saved as a pending purchase bill with `extracted_items` noting the source (`product_photo`).
  Fallback (AI off/error): an empty pending bill is not useful, so return 503 with a clear message and
  the app offers the receipt path or manual entry.

### Checkout: cart pricing and the sale step (code)

- `POST /api/merchants/{id}/cart/price` — body `{lines: [{barcode, qty}]}` → each line matched to a stock
  item by `gs1_barcode`, priced at `selling_price_paise`; returns priced lines, total, unknown barcodes,
  and stock warnings (would go below zero, would drop below reorder level). Pure read.
- `POST /api/merchants/{id}/sales` — body `{lines: [{stockItemId, qty}], paymentMode, customerId?, source:
  "button" | "agent"}` → in one transaction: insert `bills` + `bill_items`, insert `stock_movements` OUT,
  decrement `qty_on_hand`, write `cost_at_movement_paise` = the item's `unit_cost_paise` on each OUT
  movement (the P&L's cost of goods reads it), and for `khata` insert a `khata_entries` row (source `sale`) and the WhatsApp
  confirmation event if opted in. Rejects: unknown item, qty ≤ 0, khata without a customer. Unknown barcodes never reach a sale
  (`bill_items.stock_item_id` is required): the cart shows them and the merchant removes them. Selling below
  zero stock is allowed: stock floors at 0 with an ADJUST movement for the gap (owner decision 2).
  Returns the bill id and the updated stock of the sold items.

### Checkout agent (`checkout_agent`, `app/agents/checkout.py`)

ReAct, decision-11 pattern. Input: the priced cart (from `cart/price`) and the merchant's note.
Tools (read-only, merchant-bound): `lookup_barcode`, `stock_levels`, `find_customer` (khata customers by
name). No Paytm MCP tools: a Paytm sale is recorded as the merchant says (owner decision 1). Structured output:

```python
class CheckoutPlan(BaseModel):
    paymentMode: Literal["paytm_upi", "cash", "card", "other_upi", "khata"]
    customerId: str | None          # required for khata
    warnings: list[Literal["unknown_barcode", "stock_below_zero", "low_stock_after_sale",
                           "customer_not_found", "payment_unclear"]]
    reply: str                      # one or two sentences for the merchant, guarded
```

Rules after the agent: lines are **always** the scanned cart (the plan carries no lines); `customerId` must
be one of the shop's customers; khata needs a customer; if `payment_unclear` or `customer_not_found`, do
not record — return the plan so the merchant finishes with the button. Otherwise call the same sale step
with `source: "agent"`. Endpoint: `POST /api/ai/merchants/{id}/checkout` → `{plan, billId | null, reply}`.
Fallback: AI off/error → no sale; the app shows the button path.

### Frontend

- **Checkout screen** `/{lang}/app/checkout` (entry from Home and Stock): camera scanner using a ZXing-based
  library (covers every listed format); a typed-barcode field and "pick from stock" as the fallback for
  laptops; cart list; note field with the existing browser speech input; the two checkout buttons.
- **Stock screen:** "Add stock" offers *Photo of products* and *Distributor receipt*; both end on the
  existing bill-review screen.
- **Demo barcode sheet:** a page that renders the seed barcodes for the current shop as printable
  barcodes, so the demo can scan them off a second screen or paper.
- Strings in `i18n/*.json`; DESIGN.md rules for layout and components.

### Docs to keep current

`CLAUDE.md` (status + known gaps), `API/README.md` (agents table, endpoints), `frontend/README.md`
(endpoint table), `app/agents/__init__.py` roster.

## Owner decisions (2026-11-29)

1. **Paid by Paytm at checkout: just record it.** A `paytm_upi` checkout sale is recorded as `PAID` with
   no Paytm order behind it (`paytm_order_id` / `paytm_txn_id` null). No QR, no waiting for Paytm's event.
2. **Selling more than the stock says: allow it, floor at 0.** The sale is recorded in full; stock is set
   to 0 and the gap is logged as an `ADJUST` movement (ref_type `manual`), and the response warns the
   merchant (`stock_below_zero`).

## Known side effect

A cash sale recorded at checkout is a `bills` row, so it is already in the P&L revenue. If the merchant
also types a cash-sales total for the same period (`cash_sales_entries`), cash is counted twice. For the
demo this is acceptable; the fix later is to subtract checkout cash bills from the typed total.

## Left to the builder

- Choice of scanning and barcode-rendering libraries, and exact component structure.
- Exact prompts, tool descriptions and schema field descriptions.
- How duplicate scans merge in the cart (same barcode → qty + 1).
- Test design: API tests for `cart/price` and `sales`, agent tests with the scripted fake model, following
  `API/tests/test_agents.py`.
