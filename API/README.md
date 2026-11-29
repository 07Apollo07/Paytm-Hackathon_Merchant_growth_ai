# API — Paytm Saakh backend

One FastAPI app, one container:

| Path | What |
| --- | --- |
| `/paytm/...` | **Paytm Payments API mock.** Same paths and `{head, body}` envelope as [Paytm's API docs](https://www.paytmpayments.com/docs/api/initiate-transaction-api), backed by the `backup_paytm_*` tables. No checksum is verified. |
| `/mcp/paytm` | **Paytm MCP server mock.** The 24 tools of [Paytm's MCP server](https://www.paytmpayments.com/docs/mcp-server-overview), streamable HTTP. |
| `/api/...` | **Saakh API** for the frontend: one GET per screen plus action POSTs. Contract: `app/saakh/models.py`; endpoint table in `frontend/README.md`. Responses are `{data, source}`; money is a rupee string. |
| `/api/ai/...` | **AI agents** (LangChain → LiteLLM). Each answers even with AI off, from a rule/template fallback. See [AI agents](#ai-agents). |
| `/mcp/saakh` | Saakh tools for the agents over MCP (next; today agents call them in-process) |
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
| `LLM_BASE_URL` | empty (AI off) | LiteLLM's OpenAI-compatible URL, e.g. `http://localhost:9002/v1`. Empty = every agent uses its fallback |
| `LLM_API_KEY` | empty | A LiteLLM virtual key |
| `LLM_MODEL` / `LLM_MODEL_FAST` / `LLM_MODEL_VISION` | `saakh-chat` / = chat / = chat | LiteLLM model aliases (create them in the LiteLLM UI, with provider fallbacks) |
| `LLM_TIMEOUT_S` | `12` | Per call; a ReAct run gets twice this. Then the fallback answers |
| `PAYTM_MCP_URL` | `internal` | Where agents reach the Paytm MCP: `internal` = in-process; or a URL (this app's `/mcp/paytm/`, a LiteLLM MCP gateway, a real Paytm MCP) |

Local runs read `API/.env` (copy `API/.env.example`); real environment variables win.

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

## AI agents

Rule for every agent: **code computes, the model phrases, guardrails check, a template catches failures.**
Models are reached only through LangChain's `ChatOpenAI` pointed at LiteLLM (`app/agents/llm.py`); LiteLLM
does provider routing, fallbacks and Langfuse logging.

| Agent | Status | Endpoint (`/api/ai/...`) | How it works |
| --- | --- | --- | --- |
| `money_coach` | **ReAct, done** | `POST merchants/{id}/ask` → `CoachReply` | LangChain `create_agent` with read-only **Paytm MCP tools** (orders, settlements, refunds, links, subscriptions, VPA) and Saakh tools (offers, P&L, cash flow, khata, stock, device, reorder). Returns a `CoachAnswer` (structured output: `answer`, `topic`, `screen`). |
| `checkout_agent` | **ReAct, done** | `POST merchants/{id}/checkout` → `CheckoutResult` | Barcode cart checkout. Tools: `lookup_barcode`, `stock_levels`, `find_customer`. Returns a `CheckoutPlan` (payment mode, customer, warnings, reply) with **no lines**; code checks the customer belongs to the shop and records the sale through the same step as the Checkout button (`engines.record_sale`). Anything unclear → nothing recorded. |
| `stock_photo_reader` | **structured output, done** | `POST merchants/{id}/stock-in/photo` → `BillPhotoResult` | Photo of the goods → items picked from the shop's own stock list with counts; code drops unknown ids, prices at the last purchase rate, marks low confidence unclear, saves a pending bill for review. 503 when nothing was read. |
| `brief_narrator` | first pass, to rework | `GET merchants/{id}/brief` | One call phrasing the morning brief |
| `khata_listener` | first pass, to rework | `POST merchants/{id}/khata/parse` | Structured output, checked by rules; regex fallback |
| `bill_reader` | first pass, to rework | `POST merchants/{id}/purchase-bills/photo` | Vision structured output → pending bill for review |
| `device_doctor` | first pass, to rework | `POST merchants/{id}/device/doctor` | Rules pick the step and raise the ticket; model explains |
| | | `GET status` | AI on/off, LiteLLM reachable, model aliases |

**Paytm MCP for agents** (`app/agents/mcp_tools.py`): the MCP 2.x `Client` connects to `app/paytm_mcp.py`
in-process (or to `PAYTM_MCP_URL`), lists the tools and wraps each as a LangChain tool. `mid` is removed
from every schema and filled in with the merchant being served. Only the read-only tools (`READ_ONLY`)
are handed out; money-moving tools need a merchant-approval step first. (`langchain-mcp-adapters` isn't
used: it pins `mcp<2`.)

**Guardrails** (`app/agents/guard.py`): every number in a reply must appear in the tool results, the facts
code passed in, or the merchant's words (Indian digit scripts and `1,25,000` grouping are normalised;
rounding a code figure to the nearest 100/1,000 is allowed). Banned phrases: recommended/best offer,
"rejected", loan promises, claims of moving money. A failed check returns the fallback.

**Logging:** every run writes an `events` row (`source='system'`, `type='agent_run'`: agent, source,
fallback reason, model, latency, tools used, invented numbers). `/api/console` counts them for the
AI-safety panel. Eval pass rate stays null until Langfuse evals exist.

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
app/agents/           AI agents: llm.py (ChatOpenAI → LiteLLM), runtime.py (react/say/extract + fallback +
                      logging), guard.py, mcp_tools.py (Paytm MCP → LangChain), tools.py (Saakh tools),
                      one file per agent, routes.py (/api/ai)
db/schema.sql         canonical schema         seeding/   synthetic data
tests/                pytest (Paytm mock, Paytm MCP over HTTP, Saakh API views + actions, agents with
                      AI off and with a scripted fake model)
```
