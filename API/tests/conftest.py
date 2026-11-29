"""Tests seed their own small database (Sunita, Raju, Gupta, Shinde; 2 years) in a temp folder,
so they never touch data/saakh.db and stay fast."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parent.parent
_tmp = Path(tempfile.mkdtemp(prefix="saakh-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'saakh.db').as_posix()}"
os.environ["SEED_IF_MISSING"] = "false"
os.environ["LLM_BASE_URL"] = ""  # tests run the non-AI fallbacks; a fake model is patched in where needed
subprocess.run([sys.executable, "-m", "seeding.seed", "--reset", "--merchants", "4"], cwd=API_DIR, check=True,
               stdout=subprocess.DEVNULL)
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
