# Paytm Saakh — Merchant Growth AI

An AI business partner for Paytm merchants (hackathon Track 1). It runs the shop (stock, distributor
bills, khata), explains money and credit (cash flow, P&L, neutral loan offers), guards against fake
payments and keeps the Soundbox working. Demo story: **Sunita Patil, Patil Kirana Stores, Kothrud,
Pune, 18 days before Diwali**. All data is synthetic; no real money moves: 10 merchants, each
simulated day by day for 2 years (stock, bills, khata, Paytm payments and settlements).

| Folder | What |
| --- | --- |
| [`API/`](API/README.md) | One FastAPI app: Saakh API (`/api`), Paytm Payments API mock (`/paytm`), Paytm MCP mock (`/mcp/paytm`), SQLite database and seeder |
| [`frontend/`](frontend/README.md) | Next.js merchant app, Soundbox emulator, WhatsApp simulator, Paytm ops console |
| `docker/` | Compose files: `api/`, `frontend/`, plus LiteLLM, SearXNG, pgAdmin |
| `docs/` | Design rules (`DESIGN.md`, `AGENTS.md`) and planning PDFs |
| [`CLAUDE.md`](CLAUDE.md) | Decisions, product rules, build order, known gaps |

## Run with Docker

```bash
cd docker/api && docker compose up -d --build        # API on :9001, database seeded on first start
cd ../frontend && docker compose up -d --build       # app on :9000
```

After changing the seeder, recreate the database volume: `docker compose down -v` in `docker/api`, then `up -d --build`.

Open http://localhost:9000/en/app (merchant app; switch shops at `/en/app/profile`), `/en/soundbox`, `/en/whatsapp`, `/en/console`,
and http://localhost:9001/docs (API docs). Locally (no Docker) the API runs on 8000 and the app on 3000.

## Run locally

```powershell
cd API
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
python -m seeding.seed --reset            # builds data/saakh.db (10 merchants x 2 years, ~30 s, ~700 MB)
uvicorn app.main:app --port 8000          # http://localhost:8000/docs
pytest -q

cd ../frontend
npm ci
"SAAKH_API_URL=http://localhost:8000/api" | Out-File -Encoding utf8 .env.local
npm run dev                               # http://localhost:3000/en/app
```

`POST /demo/reset` on the API rebuilds the data and restarts the demo clock (21 Oct 2026, 11:50 IST).

## How it fits together

```
frontend (Next.js, server-side fetch) ──SAAKH_API_URL──▶ /api   Saakh API: views + actions, all numbers from code
                                                          │
                                                          └─ paytm_client ─▶ /paytm      Paytm API mock (real Paytm paths)
LiteLLM / agents (later) ──────────────────────────────────────────────────▶ /mcp/paytm  Paytm MCP mock (24 tools)
                                                                              SQLite: API/data/saakh.db
```

The backend owns the API contract (`API/app/saakh/models.py`); the frontend mirrors it in
`frontend/src/types/api.ts`.
