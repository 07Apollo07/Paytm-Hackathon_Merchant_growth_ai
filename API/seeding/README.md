# `seeding/` — Paytm Saakh fixture generator

Generates linked merchant-domain data (never Paytm money movement) into Postgres
(Aiven). Runs in dependency order:

`merchants → customers → stock_items → stock_movements → products_prices/mrp_history →
bills + invoice_items → khata_entries/payments → reorder_drafts → pnl_snapshots /
cash_flow_forecasts → credit_health / loan_offers / device_health → backup_paytm_*`

## Run

```powershell
# from D:\Paytm test
cp seeding/.env.example .env
# fill DATABASE_URL / DATABASE_PASSWORD in .env

# dry run: print counts, touch no database
python -m seeding.seed --dry-run

# real seed (mock Paytm tables by default)
python -m seeding.seed

# wipe and rebuild at default scale (1,200 invoices / 90 days / 400 customers / 100 products)
python -m seeding.seed --reset

# bigger demo run
python -m seeding.seed --reset --txn 1500 --days 120

# switch to real Paytm staging (needs MID + KEY)
$env:USE_PAYTM_STAGING="true"
python -m seeding.seed --reset
```

Arguments:
- `--reset` / `SEED_RESET=true` — drop & recreate all tables first
- `--txn N` — invoice count override (default `SEED_TXN_COUNT=400`)
- `--days N` — history depth (default `SEED_DAYS=45`)
- `--fixtures` — also dump `seeding/fixtures.json` for offline inspection
- `--dry-run` — generate in memory, print counts, no DB writes

## What lands where

| Table | Source | Linked to Paytm via |
|-------|--------|---------------------|
| merchants/bills/invoice_items/… | local domain data | plain-text `paytm_*_id` refs (no FK) |
| backup_paytm_orders/transactions/refunds/… | mock mirror of MCP outputs | `source='mock'` column |

Paytm-owned records live in `backup_paytm_*` tables when `USE_PAYTM_STAGING=false`.
When `true`, the app attempts real staging MCP calls and falls back to mocks on any
failure — the schema never references Paytm rows with foreign keys.

## Determinism

`SEED_RNG_SEED` pins `random.Random`, so re-running with the same seed and
`--reset` reproduces identical data — useful for demos to Sunita/Raju shops.