# Paytm Saakh — merchant app (Next.js)

Merchant app (`/[lang]/app`), Soundbox emulator (`/[lang]/soundbox`), WhatsApp simulator
(`/[lang]/whatsapp`) and Paytm ops console (`/[lang]/console`). All data comes from the
Saakh API; there are no fixtures in the frontend.

## Run

```bash
npm ci
# .env.local
#   SAAKH_API_URL=http://localhost:8000/api
npm run dev                      # http://localhost:3000/en/app
```

Docker: `cd ../docker/frontend && docker compose up -d --build` → http://localhost:9000 (expects the API on host port 9001).

## Environment (server-only; never exposed to the browser)

| Var | Default | Meaning |
| --- | --- | --- |
| `SAAKH_API_URL` | — (required) | Saakh API base, e.g. `http://localhost:8000/api` |
| `SAAKH_MERCHANT_ID` | `sunita` | Default merchant until one is picked on the profile page. UUID or API alias |
| `SAAKH_WHATSAPP_MERCHANT_ID` | `raju` | Merchant in the WhatsApp simulator |
| `SAAKH_API_TIMEOUT_MS` | `8000` | Per-request timeout |

## Switching merchants

The person icon in the Home header opens `/{lang}/app/profile`, which lists every merchant
from `GET /merchants`. Picking one sets the `saakh_merchant` cookie (server-only, 30 days); all
merchant screens and actions follow it. It's a demo profile switcher, not authentication. The
WhatsApp simulator always shows Raju's "not eligible yet" story.

## API contract

The backend owns it: `API/app/saakh/models.py` (OpenAPI at `http://localhost:8000/docs`).
`src/types/api.ts` mirrors it — update that file when the API changes. Pages fetch on the
server (`src/lib/api/queries.ts`); every change goes through a Server Action
(`src/lib/actions.ts`) that calls an API command. A `409` from the API means a product rule
said no (e.g. one reminder a week) and shows as "not allowed".

| Screen | GET |
| --- | --- |
| Home | `/merchants/{id}/home` |
| Stock | `/merchants/{id}/stock` |
| Bill review | `/purchase-bills/{billId}` |
| Khata | `/merchants/{id}/khata` |
| Reorder | `/merchants/{id}/reorder-draft` |
| Money | `/merchants/{id}/money` |
| Offers | `/merchants/{id}/offers` |
| Device | `/merchants/{id}/device` |
| Soundbox | `/merchants/{id}/soundbox` |
| WhatsApp | `/merchants/{id}/whatsapp` |
| Console | `/console?days=30` |
| Profile (merchant list) | `/merchants` |
| Checkout (`/app/checkout`) | `/merchants/{id}/stock` (pick list), `/merchants/{id}/customers` |
| Demo barcodes (`/app/barcodes`) | `/merchants/{id}/stock` (rendered as Code 128) |

| Action | POST |
| --- | --- |
| Confirm bill | `/purchase-bills/{billId}/confirm` `{lines: {lineId: qty}}` |
| Add khata | `/merchants/{id}/khata/entries` `{customerName, amount, source}` |
| Send reminder | `/khata-entries/{entryId}/reminders` |
| Send reorder | `/reorder-drafts/{draftId}/send` |
| Expiry offer | `/stock-items/{itemId}/expiry-offer` |
| Acknowledge fake payment | `/fake-payment-alerts/{alertId}/acknowledge` |
| Cash sales | `/merchants/{id}/cash-sales` `{amount}` |
| Hand off to lender | `/loan-offers/{offerId}/handoff` |
| Eligibility alerts | `/merchants/{id}/eligibility-alerts` |
| Price the cart | `/merchants/{id}/cart/price` `{lines: [{barcode, qty}]}` → `CartView` (read only) |
| Check out (agent) | `/ai/merchants/{id}/checkout` `{cartId, lines: [{barcode, qty}], note?, language?}` → `CheckoutResult`; `sale: null` = nothing recorded |
| Stock-in photo | `/ai/merchants/{id}/stock-in/photo` (goods) or `/ai/merchants/{id}/purchase-bills/photo` (receipt) `{imageBase64, mimeType}` → `BillPhotoResult` → open `/bills/{billId}`; 503 = couldn't read |
| Check out (button) | `/merchants/{id}/sales` `{cartId, lines: [{stockItemId, qty}], paymentMode, customerId?}` → `SaleResult`; 409 = cart already checked out |
