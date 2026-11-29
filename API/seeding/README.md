# `seeding/` — synthetic data for Paytm Saakh

Builds `API/data/saakh.db` (SQLite) from `API/db/schema.sql`. Standard library only.
Deterministic: same `SEED_RNG_SEED` + same code = identical data. Everything is dated
relative to the demo date, never today's date.

```powershell
cd API
.\.venv\Scripts\Activate.ps1
python -m seeding.seed --dry-run     # generate + verify in memory, print the demo snapshot
python -m seeding.seed --reset       # rebuild data/saakh.db
python -m seeding.seed --reset --fixtures   # also dump seeding/fixtures.json (large)
```

Env (all optional, see `.env.example`): `DATABASE_URL`, `SEED_DEMO_DATE` (default
2026-10-21, 18 days before Diwali), `SEED_DEMO_TIME` (11:50), `SEED_RNG_SEED`.

## What it generates

| Who | What |
| --- | --- |
| **Sunita Patil**, Patil Kirana Stores, Kothrud (Marathi, Soundbox, 14 months on Paytm) | Full simulation since joining Paytm: 34-item catalog, 3 distributors with visit days and credit terms, purchase bills, itemised sales, FIFO perishables with expiry write-off, khata with WhatsApp confirmations, reminders and Paytm links, rent/electricity/salary |
| **Raju Sabziwala**, Hadapsar (Hindi, QR only, 3 months on Paytm) | Sales (no items), Paytm QR payments, a WhatsApp loan question |
| 48 more Pune merchants (15/15/8/7/5 by segment) | Daily Paytm settlements, devices (some silent), consent — for the console |
| Paytm side (`backup_paytm_*`, `source='local_mock'`) | Orders and transactions for every Paytm payment, failed attempts, duplicate-payment refunds, T+1 settlements, payment links, static QRs |
| 3 mock lenders | Lender A (6 months, ₹35k / ₹60k tiers), B (6 months, ₹25k), C (18 months, ₹60k) |

Computed tables (`daily_hisaab`, `pnl_snapshots`, `cash_flow_forecasts`, `credit_health`,
`loan_offers`, `reorder_drafts`) are intentionally empty: the API engines fill them.

## Pinned demo state (everything else is simulated)

- Sweets boxes: 6 left (a stock-count adjustment the night before)
- Khata owed: Meena ₹1,200 (12 days), Arif ₹650 (5 days), Rahul ₹450 (today, by voice)
- Shree Traders bill from yesterday, pending review: oil ₹152/L (last bill ₹145), biscuits 48 with the 12+1 scheme missed, sugar quantity unclear
- Fake payment: ₹340 claimed at 11:42 with no matching Paytm transaction
- Lender A's ₹60,000 tier sits exactly ₹200/day above Sunita's 30-day Paytm average
- Lender C needs 18 months (Sunita has 14); everyone needs 6 (Raju has 3)

## Checks run after every load

Foreign keys; stock on hand = sum of movements; no negative stock; itemised bills = sum of
items; every Paytm bill has a SUCCESS transaction for the same amount; settlements = previous
day's transactions minus refunds; paid khata entries are fully paid. Exit code 2 if any fail.

## Files

`config.py` env + demo clock · `catalog.py` Sunita's items, distributors, seasonality ·
`personas.py` the 50 merchants · `generate.py` the simulation · `seed.py` CLI, loader, checks.
`dashboard.html` was built for the old fixture format and is stale.
