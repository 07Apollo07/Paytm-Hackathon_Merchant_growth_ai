"""Paytm Saakh API: one app, one container.

  /paytm/...        Paytm Payments API mock (real Paytm paths)       -> app/paytm_mock
  /mcp/paytm/       Paytm MCP server mock (24 tools, streamable HTTP) -> app/paytm_mcp.py
  /api/...          Saakh API for the frontend (contract: app/saakh/models.py)
  /api/ai/...       AI agents (LangChain -> LiteLLM), each with a non-AI fallback -> app/agents
  /mcp/saakh/       Saakh read tools for agents                       (next)
  /docs             OpenAPI docs

Run:  uvicorn app.main:app --reload      (from API/)
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings

from seeding.config import API_DIR
from seeding.seed import pristine_path, remove_db

from . import clock, config, paytm_client
from .db import engine, scalar, tx
from .paytm_mcp import mcp as paytm_mcp
from .paytm_mock.envelope import PaytmError, fail
from .paytm_mock.routes import router as paytm_router
from .agents.routes import router as ai_router
from .saakh.routes import router as saakh_router

log = logging.getLogger("saakh")


def ensure_database():
    if config.DB_PATH.exists() or not config.SEED_IF_MISSING:
        return
    log.warning("Database %s missing; seeding it now", config.DB_PATH)
    subprocess.run([sys.executable, "-m", "seeding.seed", "--reset"], cwd=str(API_DIR),
                   check=True)


# MCP servers mounted inside FastAPI. Stateless + JSON responses suit LiteLLM's MCP gateway.
_mcp_security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
paytm_mcp_app = paytm_mcp.streamable_http_app(streamable_http_path="/", stateless_http=True, json_response=True,
                                              transport_security=_mcp_security)


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_database()
    async with paytm_mcp.session_manager.run():
        yield


app = FastAPI(
    title="Paytm Saakh API",
    version="0.1.0",
    description="Saakh API, Paytm Payments API mock (/paytm) and MCP servers (/mcp/*). All data is synthetic.",
    lifespan=lifespan,
)
paytm_client.use_internal_app(app)


@app.exception_handler(PaytmError)
async def paytm_error(_: Request, err: PaytmError):
    return JSONResponse(fail(err))  # HTTP 200 with a failure resultInfo, like Paytm


app.include_router(saakh_router, prefix="/api")
app.include_router(ai_router, prefix="/api")
app.include_router(paytm_router, prefix="/paytm")
app.mount("/mcp/paytm", paytm_mcp_app)


class McpNoRedirect:
    """Serve /mcp/paytm and /mcp/paytm/ alike; MCP clients often don't follow a 307 on POST."""
    paths = {"/mcp/paytm"}

    def __init__(self, asgi_app):
        self.app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] in self.paths:
            scope = {**scope, "path": scope["path"] + "/", "raw_path": (scope["path"] + "/").encode()}
        await self.app(scope, receive, send)


app.add_middleware(McpNoRedirect)


@app.get("/health", tags=["Ops"])
def health():
    with tx() as c:
        merchants = scalar(c, "SELECT COUNT(*) FROM merchants")
    return {"status": "ok", "demoMode": config.DEMO_MODE, "now": clock.ts(), "merchants": merchants,
            "database": str(config.DB_PATH)}


@app.post("/demo/reset", tags=["Ops"])
def demo_reset():
    """Put the database back to its freshly seeded state and restart the demo clock.
    Restores the pristine copy the seeder saved (seconds); reseeds only if that copy is missing."""
    engine.dispose()
    pristine = pristine_path(config.DB_PATH)
    if pristine.exists():
        remove_db(config.DB_PATH)
        shutil.copyfile(pristine, config.DB_PATH)
    else:
        subprocess.run([sys.executable, "-m", "seeding.seed", "--reset"], cwd=str(API_DIR),
                       check=True, capture_output=True)
    clock.reset()
    return {"status": "reset", "now": clock.ts()}
