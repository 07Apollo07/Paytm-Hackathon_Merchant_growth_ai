"""Mock Paytm staging tables used when USE_PAYTM_STAGING=false.

These mirror the MCP tool outputs (orders, transactions, refunds, settlements,
payment links, subscriptions, QR codes) stored locally so the app never breaks
when staging credentials are unavailable.  Every row carries ``source='mock'``.
Paytm-facing columns are plain text references — never foreign keys here.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import random
from datetime import date, datetime, time, timedelta

from .config import SEED_DAYS, SEED_TXN_COUNT
from .entities import demo_shops
from .seed_data import money, daykey

DEFAULT_TXN_CAP = SEED_TXN_COUNT


def _scale(txn_cap: int | None) -> int:
    """Scale factor relative to default txn cap, min 1."""
    if txn_cap is None:
        return 1
    return max(1, round(txn_cap / DEFAULT_TXN_CAP))


def _invoice_ids(shops: list[dict]) -> list[str]:
    return [f"ORD-{(date.today() - timedelta(days=i)).strftime('%Y%m%d')}-{j:04d}"
            for s in shops for i in range(5) for j in range(1, 6)]


def gen_paytm_orders(rng: random.Random, shops: list[dict], scale: int = 1) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for j in range(1, 11 * scale + 1):
            oid = f"PTM-{s['id'].upper()}-{daykey(date.today())}-{j:03d}"
            amt = money(rng.uniform(100, 3000))
            out.append({
                "id": oid,
                "order_id": oid,
                "merchant_mid": s["paytm_mid"],
                "amount": float(amt),
                "currency": "INR",
                "status": rng.choice(["SUCCESS", "SUCCESS", "PENDING", "FAILED"]),
                "source": "mock",
                "created_at": datetime.now().isoformat(),
            })
    return out


def gen_paytm_transactions(rng: random.Random, shops: list[dict], scale: int = 1) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for j in range(1, 16 * scale + 1):
            tid = f"TXN-{s['id'].upper()}-{daykey(date.today())}-{j:03d}"
            amt = money(rng.uniform(50, 5000))
            out.append({
                "id": tid,
                "txn_id": tid,
                "order_id": f"PTM-{s['id'].upper()}-{daykey(date.today())}-{(j % 10) + 1:03d}",
                "amount": float(amt),
                "payment_mode": rng.choice(["UPI", "CC", "DC", "NET_BANKING", "PW"]),
                "status": rng.choice(["SUCCESS", "SUCCESS", "PENDING"]),
                "source": "mock",
                "created_at": datetime.now().isoformat(),
            })
    return out


def gen_paytm_refunds(rng: random.Random, shops: list[dict], scale: int = 1) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for j in range(1, 6 * scale + 1):
            rid = f"REF-{s['id'].upper()}-{daykey(date.today())}-{j:03d}"
            amt = money(rng.uniform(100, 2000))
            out.append({
                "id": rid,
                "refund_id": rid,
                "txn_id": f"TXN-{s['id'].upper()}-{daykey(date.today())}-{(j % 15) + 1:03d}",
                "amount": float(amt),
                "status": rng.choice(["SUCCESS", "PENDING", "FAILED"]),
                "reason": "Customer request",
                "source": "mock",
                "created_at": datetime.now().isoformat(),
            })
    return out


def gen_paytm_settlements(rng: random.Random, shops: list[dict], scale: int = 1) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for j in range(1, 4 * scale + 1):
            sid = f"STL-{s['id'].upper()}-{daykey(date.today() - timedelta(days=j))}-{j:03d}"
            amt = money(rng.uniform(5000, 50000))
            out.append({
                "id": sid,
                "settlement_id": sid,
                "merchant_mid": s["paytm_mid"],
                "settled_date": (date.today() - timedelta(days=j)).isoformat(),
                "amount": float(amt),
                "status": "SETTLED",
                "source": "mock",
                "created_at": datetime.now().isoformat(),
            })
    return out


def gen_paytm_links(rng: random.Random, shops: list[dict], scale: int = 1) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for j in range(1, 6 * scale + 1):
            lid = f"PL-{s['id'].upper()}-{daykey(date.today())}-{j:03d}"
            amt = money(rng.uniform(200, 4000))
            out.append({
                "id": lid,
                "link_id": lid,
                "merchant_mid": s["paytm_mid"],
                "amount": float(amt),
                "status": rng.choice(["ACTIVE", "EXPIRED", "PAID"]),
                "created_at": datetime.now().isoformat(),
                "source": "mock",
            })
    return out


def gen_paytm_subscriptions(rng: random.Random, shops: list[dict], scale: int = 1) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for j in range(1, 4 * scale + 1):
            sid = f"SUB-{s['id'].upper()}-{daykey(date.today())}-{j:03d}"
            out.append({
                "id": sid,
                "subscription_id": sid,
                "merchant_mid": s["paytm_mid"],
                "amount": float(money(rng.uniform(99, 999))),
                "status": rng.choice(["ACTIVE", "PAUSED", "CANCELLED"]),
                "source": "mock",
                "created_at": datetime.now().isoformat(),
            })
    return out


def gen_paytm_qr(rng: random.Random, shops: list[dict], scale: int = 1) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for j in range(1, 3 * scale + 1):
            qid = f"QR-{s['id'].upper()}-{daykey(date.today())}-{j:02d}"
            out.append({
                "id": qid,
                "qr_id": qid,
                "merchant_mid": s["paytm_mid"],
                "amount": float(money(rng.uniform(100, 2000))),
                "status": "ACTIVE",
                "source": "mock",
                "created_at": datetime.now().isoformat(),
            })
    return out


def generate_all(rng: random.Random, shops: list[dict],
                 txn_cap: int | None = None, days: int | None = None) -> dict:
    scale = _scale(txn_cap)
    return {
        "orders": gen_paytm_orders(rng, shops, scale),
        "transactions": gen_paytm_transactions(rng, shops, scale),
        "refunds": gen_paytm_refunds(rng, shops, scale),
        "settlements": gen_paytm_settlements(rng, shops, scale),
        "links": gen_paytm_links(rng, shops, scale),
        "subscriptions": gen_paytm_subscriptions(rng, shops, scale),
        "qr_codes": gen_paytm_qr(rng, shops, scale),
    }


__all__ = ["generate_all", "gen_paytm_orders", "gen_paytm_transactions",
           "gen_paytm_refunds", "gen_paytm_settlements", "gen_paytm_links",
           "gen_paytm_subscriptions", "gen_paytm_qr"]