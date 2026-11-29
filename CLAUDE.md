# CLAUDE.md — Paytm Saakh

Paytm Saakh is an AI business partner for Paytm merchants (hackathon Track 1: Merchant Growth AI). It runs the shop (stock, khata, bills), grows sales, explains money and credit (the loan module), guards against fake payments and keeps Paytm devices working. Demo hero: **Sunita Patil, Patil Kirana Stores, Kothrud, Pune**, 18 days before Diwali. Counter-example: **Raju Sabziwala**, a QR-only vegetable stall in Hadapsar who is "not eligible yet".

Read before changing anything:

| Doc | What it decides |
| --- | --- |
| `Phased build plan.md` | Feature phases 0–7 and the demo cut line. **Build order follows this.** |
| `Postgres Schema — Non-Paytm Data.md` | Data model. **The DDL at the end of this doc is the canonical schema.** |
| `docs/DESIGN.md` | Every UI rule: tokens, type, components, motion, copy, a11y, screen specs. Wins over any skill. |
| `docs/AGENTS.md` | Web platform target (Baseline Widely available) and Core Web Vitals budget. |
| `docs/Paytm Saakh Build Plan.pdf` | Features, tech stack, architecture, demo story, gaps, pitch deck. |
| `docs/Paytm Saakh Mock Screens.pdf` | Reference screens: Home, Bill review, Khata, Offers, WhatsApp (Raju), Ops console. |
| `docs/Paytm Hackathon Winners What Won and Why.pdf` | What judges reward: one story, depth over breadth, AI proposes / rules decide, demo never breaks. |
| `tasks.md` | Design-first workflow and skill setup checklist. |

## Repo layout

```
API/            Python backend (FastAPI). Includes the mock Paytm layer and seeding.
  seeding/      Synthetic data generator → Postgres (python -m seeding.seed, run from API/)
frontend/       Next.js (App Router) + TypeScript + Tailwind + shadcn/ui merchant app,
                /soundbox emulator, WhatsApp simulator, /console ops view
docs/           Design rules and planning PDFs
```

## Decisions already made (don't re-litigate)

1. **No Paytm test/staging merchant account.** Everything Paytm would own (orders, transactions, refunds, settlements, payment links, subscriptions, QR codes) lives in the local `backup_paytm_*` Postgres tables. `USE_PAYTM_STAGING` stays `false`. Rows carry `source = 'local_mock'`, and the UI shows the `DemoChip` on that data.
2. **The API folder hosts the Paytm side as a mock service.** It exposes functions named after the Paytm MCP tools (`fetch_all_orders`, `fetch_order_status`, `create_payment_link`, `fetch_settlements_by_date`, `validate_vpa`, …) backed by `backup_paytm_*`, so a real Paytm integration could later be swapped in behind the same interface.
3. **Postgres, not SQLite** (overrides the Build Plan PDF). Connect only through `DATABASE_URL`. Local Postgres first; later the cloud instance (Aiven) or self-hosted. Never hard-code hosts or passwords; never commit `.env`.
4. **Local tables never copy a Paytm record.** They hold plain-text references (`paytm_order_id`, `paytm_txn_id`, `paytm_link_id`, `paytm_vpa`). These are never foreign keys. The API joins the two sides at query time.

## Product rules (hard constraints)

- **Saakh never moves money.** No tool, endpoint or agent action initiates a payment, refund or loan. Loans hand off to the lending partner's own journey.
- **Every rupee figure comes from code, never from the LLM.** A guardrail rejects any rupee amount in model output that the backend didn't produce, and the reply falls back to a template.
- **Saakh suggests; the merchant decides.** Reorders, khata reminders, customer offers and discounts are drafts until the merchant approves. Send at most one reminder a week per customer, and message only customers who opted in.
- **Loan offers are neutral (RBI Digital Lending Directions).** Show every matching offer with all 7 fields in this order: lender, amount, term, APR, repayment obligation, penal charges, KFS link. Sort by lowest APR. Never add a "recommended" badge. Name each lender that didn't match and why. Say "not eligible yet", never "rejected".
- **Every AI call goes through LiteLLM and has a non-AI fallback** (rules, templates or cached fixtures), so the demo cannot break on bad Wi-Fi.
- **P&L is labelled "from your Paytm sales and bills".** Paytm doesn't see cash, so offer an optional cash-sales entry.
- Consent is explicit, logged and revocable per scope (`consent_records`). Hash customer payer IDs.

## Tech stack

- **API:** FastAPI, Python (the plan says 3.12; the existing `API/.venv` is 3.11), SQLAlchemy, Postgres via `DATABASE_URL`, pytest.
- **AI:** LiteLLM proxy (routing, fallbacks, guardrails, read-only MCP gateway), Langfuse evals, Sarvam (STT/TTS direct; chat via LiteLLM), n8n workflows, Cognee memory.
- **Frontend:** Next.js App Router, TypeScript, Tailwind v4, shadcn/ui, React Bits + Motion, Zustand, `next/font` (Inter + Noto Sans Devanagari). Mobile-first PWA, `max-w-[480px]`.
- **i18n:** `i18n/{mr,hi,en,kn,ta}.json`. No hard-coded strings in components.

## Build order

Phase 0 Foundation → 1 Know the shop → 2 Smarter stock → 3 See the money → 4 Credit → 5 Grow with context → 6 Protect and support → 7 Paytm's side. See `Phased build plan.md`.

**Demo cut line (~3 min):** demo Phases 0–4, the fake payment guard and the console in full. From the later phases, demo one item each: an expiry scan with a discount, and the hardware debugger. Everything else goes on a roadmap slide. Go for depth over breadth.

## Commands

```powershell
# Seeding (run from API/, venv active)
cd API; .\.venv\Scripts\Activate.ps1
python -m seeding.seed --dry-run            # generate, print counts, no DB
python -m seeding.seed --reset              # drop + rebuild + seed (needs DATABASE_URL)
python -m seeding.seed --reset --fixtures   # also dump seeding/fixtures.json
```

API and frontend commands: TBD when those are scaffolded. Add them here.

## Known gaps to fix (found on 2026-11-29 review)

- **The seeding DDL doesn't match the canonical schema doc.** Seeding uses TEXT ids, has no `shops`, `consent_records`, `events`, `daily_hisaab` or `fake_payment_alerts`, adds `invoice_items`, `products_prices` and `mrp_history`, and renames columns. Bring seeding in line with the doc (or update the doc first).
- **`seed.py` and `orchestrator.py` carry two conflicting DDLs.** `seed.py` runs first, so inserts of `merchants.customer_tilt`/`category_tilt` and `stock_items.stock` will fail against a real database.
- Seeding writes `source='mock'`, but the doc's CHECK constraint expects `'local_mock'`.
- **The seed personas don't match the plan.** Seeding has Delhi/Noida shops in `en-IN`, plus "Raju General Store". The plan has Sunita in Kothrud, Pune (Marathi) and Raju Sabziwala in Hadapsar (Hindi, about 3 months of Paytm history). The plan calls for 50 merchants × 5 segments × 180 days; seeding has 4 shops × 90 days.
- **Bugs in the schema doc DDL:**
  - `CREATE INDEX idx_orders_merchant ON orders IF EXISTS;` is invalid SQL.
  - `daily_hisaab.hisaab_date UNIQUE` should be `UNIQUE (shop_id, hisaab_date)`.
  - `merchants.staging_key` stores a secret that isn't needed without a Paytm account.
  - `loan_offers` has no `penal_charges` column and no "didn't match" reason.
  - There's no distributors table and no customer opt-in flag.
- **Open calls in `Phased build plan.md`:** the cab-issue "intermediate holding" (can't hold money; proposal is to hold the confirmation instead), the GS1 expiry fallback, the P&L labelling, and the news source for the seasonal agent.

## Skills and plugins (project scope, `.claude/`)

- `frontend-design`, `superpowers`, `modern-web-guidance` (plugins, enabled in `.claude/settings.json`)
- `design-taste-frontend` (`.claude/skills/`). It targets marketing sites. Its WebGL, shader and photo effects are **banned in the merchant app** by DESIGN.md §6. Use it only for a pitch landing page or the console header, and DESIGN.md wins on any conflict.
- Before building images, forms, dialogs or anything performance-sensitive, search Modern Web Guidance for the relevant guide.

## Working conventions

- Git: commit only when asked; branch off `main` first.
- Secrets live in `.env` (gitignored). Ask the user for credentials (cloud Postgres, LiteLLM keys, Sarvam, Langfuse) when they're needed. Never invent them.
- Use one `formatINR()` helper (`en-IN`, INR, 0 decimals). Use Western digits in every language.
- Zustand never computes or persists money amounts.
