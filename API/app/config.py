"""App settings from environment variables. Every one has a working default."""

from __future__ import annotations

import os
from datetime import date, time

from seeding.config import API_DIR, sqlite_path

try:  # API/.env for local runs; real environment variables (Docker, tests) always win
    from dotenv import load_dotenv
    load_dotenv(API_DIR / ".env", override=False)
except ImportError:  # pragma: no cover
    pass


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

# Where agents reach the Paytm MCP server: "internal" = in-process (app/paytm_mcp.py), or a URL
# (e.g. http://localhost:8000/mcp/paytm/ or a LiteLLM MCP gateway) for a real Paytm MCP later.
PAYTM_MCP_URL: str = os.getenv("PAYTM_MCP_URL", "internal").strip()

# MID used by MCP tools when the caller doesn't pass one. Empty = Sunita's shop.
PAYTM_DEFAULT_MID: str = os.getenv("PAYTM_DEFAULT_MID", "")

# Public base URL used in generated links/files (payment links, xlsx exports).
PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")

# Seed the database on startup if the file is missing (used by the Docker image).
SEED_IF_MISSING: bool = _bool("SEED_IF_MISSING", "true")

# ------------------------------------------------------------------ AI (LiteLLM, OpenAI-compatible)
# Every agent calls the LiteLLM proxy through LangChain's ChatOpenAI. Empty LLM_BASE_URL = AI off:
# every agent answers from its rules/template fallback, so the demo still runs.
LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")   # e.g. http://localhost:9002/v1
LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")                         # a LiteLLM virtual key
# Model names are LiteLLM aliases; routing and provider fallbacks live in LiteLLM, not here.
LLM_MODEL: str = os.getenv("LLM_MODEL", "saakh-chat")                   # tool use, reasoning
LLM_MODEL_FAST: str = os.getenv("LLM_MODEL_FAST", "") or LLM_MODEL      # short phrasing, parsing
LLM_MODEL_VISION: str = os.getenv("LLM_MODEL_VISION", "") or LLM_MODEL  # bill photos
LLM_TIMEOUT_S: float = float(os.getenv("LLM_TIMEOUT_S", "12"))          # whole agent run, then fallback
LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0.2"))
AI_ENABLED: bool = _bool("AI_ENABLED", "true") and bool(LLM_BASE_URL)
