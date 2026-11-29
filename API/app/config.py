"""App settings from environment variables. Every one has a working default."""

from __future__ import annotations

import os
from datetime import date, time

from seeding.config import sqlite_path


def _bool(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./data/saakh.db")
DB_PATH = sqlite_path(DATABASE_URL)

# Demo clock: in demo mode "now" starts at DEMO_DATE DEMO_TIME when the app boots and runs forward.
DEMO_MODE: bool = _bool("DEMO_MODE", "true")
DEMO_DATE: date = date.fromisoformat(os.getenv("SEED_DEMO_DATE", "2026-10-21"))
DEMO_TIME: time = time.fromisoformat(os.getenv("SEED_DEMO_TIME", "11:50"))

# Where Saakh code and the Paytm MCP send Paytm API calls.
#   "internal" = this app's own /paytm mock, called in-process (no network)
#   a URL      = e.g. http://localhost:8000/paytm, or a real Paytm host later
PAYTM_BASE_URL: str = os.getenv("PAYTM_BASE_URL", "internal")

# MID used by MCP tools when the caller doesn't pass one. Empty = Sunita's shop.
PAYTM_DEFAULT_MID: str = os.getenv("PAYTM_DEFAULT_MID", "")

# Public base URL used in generated links/files (payment links, xlsx exports).
PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")

# Seed the database on startup if the file is missing (used by the Docker image).
SEED_IF_MISSING: bool = _bool("SEED_IF_MISSING", "true")
