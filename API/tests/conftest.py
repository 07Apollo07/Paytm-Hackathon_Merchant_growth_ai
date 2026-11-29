"""Tests run against a throwaway copy of data/saakh.db (build it first: python -m seeding.seed --reset)."""

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parent.parent
SOURCE_DB = API_DIR / "data" / "saakh.db"

_tmp = Path(tempfile.mkdtemp(prefix="saakh-test-"))
if not SOURCE_DB.exists():
    raise SystemExit("data/saakh.db missing; run: python -m seeding.seed --reset")
shutil.copy(SOURCE_DB, _tmp / "saakh.db")
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'saakh.db').as_posix()}"
os.environ["SEED_IF_MISSING"] = "false"
sys.path.insert(0, str(API_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def mid(client):
    rows = client.get("/paytm/sim/merchants").json()["merchants"]
    return rows[0]["mid"]  # Sunita


def paytm(client, path: str, body: dict, head: dict | None = None, params: dict | None = None) -> dict:
    r = client.post(f"/paytm{path}", json={"head": head or {}, "body": body}, params=params)
    assert r.status_code == 200, r.text
    return r.json()["body"]
