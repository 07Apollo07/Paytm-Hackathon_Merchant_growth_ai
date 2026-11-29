# `seeding/` — synthetic data for Paytm Saakh

Builds `API/data/saakh.db` (SQLite) from `API/db/schema.sql`. Standard library only.
Deterministic: same `SEED_RNG_SEED` + same code = identical data. Everything is dated
relative to the demo date, never today's date.

```powershell
cd API
.\.venv\Scripts\Activate.ps1
python -m seeding.seed --reset                  # 10 merchants x 2 years: ~30 s, ~700 MB
python -m seeding.seed --reset --merchants 4    # Sunita, Raju, Gupta, Shinde only (what the tests use)
python -m seeding.seed --dry-run --merchants 4  # generate and count rows, write nothing
```

After a successful build the file is copied to `saakh.db.seed`; `POST /demo/reset` restores
that copy in seconds.

| Env | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./data/saakh.db` | Target file, relative to `API/` |
| `SEED_MERCHANTS` | `10` | How many merchants (max 50) |
| `SEED_HISTORY_DAYS` | `730` | Days simulated before the demo date |
| `SEED_DEMO_DATE` / `SEED_DEMO_TIME` | `2026-10-21` / `11:50` | The demo "now" (18 days before Diwali) |
| `SEED_RNG_SEED` | `20261129` | Same seed = same data |

## What it generates

Every merchant is simulated **day by day for 2 years** from the catalog for its shop type
(grocery, dairy & bakery, produce, food stall, pharmacy, electronics, hardware, apparel):

- distributors with visit days and credit terms, and the purchase bills they deliver;
- itemised sales, with every sale line moving stock;
- perishables tracked batch by batch and written off when they expire;
- khata on credit sales, with WhatsApp confirmations, reminders and Paytm payment links;
- rent, electricity and salary;
- Paytm orders, transactions, failed attempts, duplicate-payment refunds and T+1 settlements;
- devices, consent and a static QR per shop.

**Before a merchant joined Paytm** (`paytm_since`), its sales are cash, card or other UPI apps only.
Merchants who are "going quiet" move their last 3 weeks of Paytm payments to rival apps.

| # | Merchant | Why it's there |
| --- | --- | --- |
| 1 | **Sunita Patil**, Patil Kirana Stores, Kothrud | The demo story (14 months on Paytm, Soundbox) |
| 2 | **Raju Sabziwala**, Hadapsar | "Not eligible yet": 3 months on Paytm, QR only |
| 3 | **Gupta General Store**, Kothrud | Console: Soundbox silent for 52 hours |
| 4 | **Shinde Medicals**, Baner | Console: asked why two offers have different APRs |
| 5+ | Generated Pune merchants | Rotate through the segments so every segment appears |

Computed tables (`daily_hisaab`, `pnl_snapshots`, `cash_flow_forecasts`, `credit_health`,
`loan_offers`, `reorder_drafts`) are left empty: the API engines fill them.

## Pinned demo state (everything else is simulated)

- Sweets boxes: 6 left (a stock-count adjustment the night before)
- Khata owed: Meena ₹1,200 (12 days), Arif ₹650 (5 days), Rahul ₹450 (today, by voice)
- Shree Traders bill from yesterday, pending review: oil ₹152/L (last bill ₹145), biscuits 48 with the 12+1 scheme missed, sugar quantity unclear
- Fake payment: ₹340 claimed at 11:42 with no matching Paytm transaction
- Lender A's ₹60,000 tier sits exactly ₹200/day above Sunita's 30-day Paytm average
- Lender C needs 18 months (Sunita has 14); every lender needs 6 (Raju has 3)

## Checks run after every load

Foreign keys; stock on hand = sum of movements; no negative stock; itemised bills = sum of
items; every Paytm bill has a SUCCESS transaction for the same amount; settlements = previous
day's transactions minus refunds; paid khata entries are fully paid. Exit code 2 if any fail
(and no pristine copy is saved).

## Files

`config.py` env + demo clock · `catalog.py` catalogs, distributors, seasonality · `personas.py`
the merchants · `generate.py` the simulation (streams one merchant at a time) · `seed.py` CLI,
loader, checks. `dashboard.html` was built for the old fixture format and is stale.
