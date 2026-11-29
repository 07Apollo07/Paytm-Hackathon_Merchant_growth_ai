"""Seeder configuration (env vars, all optional).

DATABASE_URL     sqlite:///./data/saakh.db  (relative paths resolve from API/)
SEED_DEMO_DATE   the demo "today", YYYY-MM-DD. Default 2026-10-21 = 18 days before Diwali 2026.
SEED_DEMO_TIME   the demo "now" on that day, HH:MM. Default 11:50 (just after the ₹340 fake-payment claim).
SEED_RNG_SEED    deterministic seed. Same seed + same code = byte-identical data.

Everything is generated relative to SEED_DEMO_DATE, never date.today(), so the
demo looks the same whenever it is run.
"""

from __future__ import annotations

import os
from datetime import date, time
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent

DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./data/saakh.db")
DEMO_DATE: date = date.fromisoformat(os.getenv("SEED_DEMO_DATE", "2026-10-21"))
DEMO_TIME: time = time.fromisoformat(os.getenv("SEED_DEMO_TIME", "11:50"))
RNG_SEED: int = int(os.getenv("SEED_RNG_SEED", "20261129"))

# Lakshmi Puja dates. Keep in sync with any festival calendar the API uses.
DIWALI_DATES: list[date] = [date(2024, 11, 1), date(2025, 10, 20), date(2026, 11, 8), date(2027, 10, 29)]

# Every merchant is simulated day by day for this many days before the demo date.
HISTORY_DAYS: int = int(os.getenv("SEED_HISTORY_DAYS", "730"))

# How many merchants to simulate (max 50). The first four are always Sunita, Raju, Gupta, Shinde;
# the rest rotate through the segments so every segment appears.
MERCHANTS: int = max(1, min(50, int(os.getenv("SEED_MERCHANTS", "10"))))


def sqlite_path(url: str = DATABASE_URL) -> Path:
    """sqlite:///./data/saakh.db -> API/data/saakh.db ; sqlite:////abs/path.db -> /abs/path.db"""
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        raise ValueError(f"Only sqlite URLs are supported right now, got: {url}")
    raw = url[len(prefix):]
    p = Path(raw)
    return p if p.is_absolute() else (API_DIR / p).resolve()
