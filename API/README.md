# API — Paytm Saakh backend

One FastAPI app, one container:

| Path | What |
| --- | --- |
| `/paytm/...` | **Paytm Payments API mock.** Same paths and `{head, body}` envelope as [Paytm's API docs](https://www.paytmpayments.com/docs/api/initiate-transaction-api), backed by the `backup_paytm_*` tables. No checksum is verified. |
| `/mcp/paytm` | **Paytm MCP server mock.** The 24 tools of [Paytm's MCP server](https://www.paytmpayments.com/docs/mcp-server-overview), streamable HTTP. |
| `/api/...` | **Saakh API** for the frontend: one GET per screen plus action POSTs. Contract: `app/saakh/models.py`; endpoint table in `frontend/README.md`. Responses are `{data, source}`; money is a rupee string. |
| `/mcp/saakh` | Saakh tools for the agents (next) |
| `/docs` | OpenAPI docs for everything above |
| `/health`, `POST /demo/reset` | Status; rebuild the database and restart the demo clock |

## Run

```powershell
cd API
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m seeding.seed --reset          # 10 merchants x 2 years, ~30 s, ~700 MB (the app also seeds on first start)
uvicorn app.main:app --reload           # http://localhost:8000/docs
pytest -q                               # tests seed their own 4-merchant database in a temp folder
```

Docker (from the repo root): `cd docker/api; docker compose up -d --build` → http://localhost:9001 (container port 8000).
The database lives in the `api_data` volume and is seeded on first start (~30–60 s; `docker logs -f saakh-api` shows progress).

## Settings (env)

| Var | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./data/saakh.db` | SQLite file, relative to `API/` |
| `DEMO_MODE` | `true` | Clock starts at the demo date/time on boot and runs forward |
| `SEED_DEMO_DATE` / `SEED_DEMO_TIME` | `2026-10-21` / `11:50` | The demo "now" |
| `PAYTM_BASE_URL` | `internal` | Where Paytm calls go: `internal` = this app's mock in-process; or a URL |
| `PAYTM_DEFAULT_MID` | Sunita's MID | MID MCP tools use when none is passed |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Used in payment-link and export URLs |
| `SEED_IF_MISSING` | `true` | Seed the database on startup if the file is missing |
| `SEED_MERCHANTS` | `10` | Merchants to seed (max 50), each with 2 years of data |

## Paytm API mock

All `POST`, body `{"head": {...}, "body": {...}}`, answer HTTP 200 with `body.resultInfo`
(failures too, like Paytm). Amounts are rupee strings (`"450.00"`). Find MIDs at
`GET /paytm/sim/merchants`.

| Paytm API | Path |
| --- | --- |
| Initiate Transaction | `/paytm/theia/api/v1/initiateTransaction?mid=&orderId=` |
| Process Transaction | `/paytm/theia/api/v1/processTransaction?mid=&orderId=` (head.txnToken) |
| Transaction Status | `/paytm/v3/order/status` (mock extra: `txnId` instead of `orderId`) |
| Order List | `/paytm/merchant-passbook/search/list/order/v2` |
| Export orders (mock path) | `/paytm/merchant-passbook/search/list/order/v2/export` → `fileUrl` |
| Fetch Payment Options | `/paytm/theia/api/v2/fetchPaymentOptions` |
| Fetch BIN Details | `/paytm/fetchBinDetail` |
| Fetch PCF Details | `/paytm/theia/api/v1/fetchPcfDetails` (mock: `txnAmount` instead of a txnToken) |
| Validate VPA | `/paytm/theia/api/v1/vpa/validate` |
| Refund / Refund Status / Refund List | `/paytm/refund/apply`, `/paytm/v2/refund/status`, `/paytm/merchant-passbook/api/v1/refundList` |
| Settlement List v2 / Settlement Order Detail | `/paytm/merchant-settlement-service/settlement/list/v2`, `/paytm/merchant-settlement/SettlementOrderDetail` |
| Create / Fetch / Update / Expire Link, Fetch Transaction, Resend Notification | `/paytm/link/create`, `/link/fetch`, `/link/update`, `/link/expire`, `/link/fetchTransaction`, `/link/resendNotification` |
| Create QR Code | `/paytm/paymentservices/qr/create` (`image` is null; render `qrData`) |
| Subscription create / status / cancel / pause-resume | `/paytm/subscription/create`, `/subscription/checkStatus`, `/subscription/cancel`, `/subscription/subscription/status/modify` |

**Mock behaviour:** payments complete instantly; a payer VPA containing `fail` makes one fail.
Refunds answer `PENDING` and become `SUCCESS` 10 s later. Subscriptions are approved at once.
A successful payment writes a `webhook/payment_success` event, and a `soundbox/payment_received`
event if the shop has a working Soundbox. Result codes follow Paytm's where documented; others are mock codes.

**Simulator (mock only):** `POST /paytm/sim/pay-link` (customer pays a link),
`POST /paytm/sim/pay-qr` (customer scans the shop QR), `GET /paytm/links/{linkId}` (the page a
customer opens from WhatsApp, with a demo Pay button).

## Paytm MCP mock

`http://<host>:9001/mcp/paytm` in Docker, `:8000` when run locally (streamable HTTP, stateless, JSON responses). 24 tools:
`initiate_transaction`, `process_transaction`, `fetch_order_status`, `fetch_order_by_transaction_id`,
`fetch_all_orders`, `export_orders_xlsx`, `fetch_payment_options`, `fetch_card_bin_details`,
`fetch_payment_convenience_fee`, `validate_vpa`, `initiate_refund`, `fetch_refund_status`,
`fetch_refund_list`, `fetch_settlements_by_date`, `fetch_settlement_orders`, `create_payment_link`,
`fetch_payment_links`, `update_payment_link`, `fetch_transactions_by_link_id`, `create_qr_code`,
`initiate_subscription`, `fetch_subscription_status`, `cancel_subscription`, `update_subscription_status`.

Every tool takes an optional `mid` (default: Sunita's shop). Amounts in rupees; dates `YYYY-MM-DD`.

LiteLLM (`config.yaml`; check the key names against your LiteLLM version):

```yaml
mcp_servers:
  paytm:
    url: "http://<api-host>:9001/mcp/paytm"
    transport: "http"
```

## Layout

```
app/main.py           app, MCP mounts, /health, /demo/reset
app/saakh/            models.py (contract), routes.py (/api), engines.py (eligibility, offers, cash flow,
                      P&L, festival reorder, expiry, credit health), core.py (lookup, Paytm totals, events)
app/config.py         env settings        app/clock.py   demo clock (IST)
app/db.py             SQLite via SQLAlchemy Core (plain SQL)
app/paytm_mock/       envelope.py (head/body, amounts), service.py (logic), routes.py (paths)
app/paytm_client.py   async client for the Paytm API (mock now, real later)
app/paytm_mcp.py      the 24 MCP tools, calling paytm_client
db/schema.sql         canonical schema         seeding/   synthetic data
tests/                pytest (Paytm mock, Paytm MCP over HTTP, Saakh API views + actions)
```
