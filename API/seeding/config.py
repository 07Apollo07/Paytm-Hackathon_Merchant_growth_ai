"""Environment configuration for the seeding script.

Switches:
  USE_PAYTM_STAGING: "true"  -> attempt real staging MCP calls (orders/transactions/refunds/etc.)
                        "false" or unset -> use local backup_paytm_* mock tables (default)
  DATABASE_URL / DATABASE_PASSWORD: Postgres (Aiven) connection string
  SEED_TXN_COUNT: total number of transactions/invoices to generate across history
  SEED_DAYS: how many days of history to generate (default 45)
  SEED_RNG_SEED: deterministic random seed (default 20261129)
  SEED_RESET: "true" to drop and rebuild before seeding
"""

from __future__ import annotations

import os
from typing import Final


def _bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"true", "1", "yes", "on"}


USE_PAYTM_STAGING: Final[bool] = _bool("USE_PAYTM_STAGING", "false")
SEED_TXN_COUNT: Final[int] = int(os.getenv("SEED_TXN_COUNT", "1200"))
SEED_DAYS: Final[int] = int(os.getenv("SEED_DAYS", "90"))
SEED_RNG_SEED: Final[int] = int(os.getenv("SEED_RNG_SEED", "20261129"))
SEED_RESET: Final[bool] = _bool("SEED_RESET", "false")

DATABASE_URL: Final[str | None] = os.getenv("DATABASE_URL")
DATABASE_PASSWORD: Final[str | None] = os.getenv("DATABASE_PASSWORD")

# Paytm staging credentials (only used if USE_PAYTM_STAGING=true)
PAYTM_STAGING_MID: Final[str | None] = os.getenv("PAYTM_STAGING_MID")
PAYTM_STAGING_KEY: Final[str | None] = os.getenv("PAYTM_STAGING_KEY")
PAYTM_STAGING_BASE: Final[str] = os.getenv(
    "PAYTM_STAGING_BASE", "https://securestage.paytmpayments.com/theia/api/v1"
)

# Demo merchants from the plan
DEMO_MERCHANTS: Final[list[dict]] = [
    {
        "id": "sunita-001",
        "name": "Sunita Kirana",
        "phone": "919810000001",
        "paytm_mid": "SunitaStagingMid001",
        "language": "en-IN",
        "demo_mode": True,
    },
    {
        "id": "raju-002",
        "name": "Raju General Store",
        "phone": "919810000002",
        "paytm_mid": "RajuStagingMid002",
        "language": "hi-IN",
        "demo_mode": True,
    },
]

__all__ = [
    "USE_PAYTM_STAGING",
    "SEED_TXN_COUNT",
    "SEED_DAYS",
    "SEED_RNG_SEED",
    "SEED_RESET",
    "DATABASE_URL",
    "DATABASE_PASSWORD",
    "PAYTM_STAGING_MID",
    "PAYTM_STAGING_KEY",
    "PAYTM_STAGING_BASE",
    "DEMO_MERCHANTS",
]