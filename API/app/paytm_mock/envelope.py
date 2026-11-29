"""Paytm's request/response envelope and helpers.

Every Paytm API takes {"head": {...}, "body": {...}} and answers HTTP 200 with
{"head": {...}, "body": {"resultInfo": {"resultStatus", "resultCode", "resultMsg"}, ...}}.
Failures are also HTTP 200 with a failure resultStatus, like Paytm.

Result codes follow Paytm's documented ones where known; the rest are mock codes.
"""

from __future__ import annotations

import time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PaytmRequest(BaseModel):
    """Paytm request envelope. `head.signature` is accepted and ignored (no checksum in the mock)."""
    model_config = ConfigDict(extra="allow")
    head: dict[str, Any] = Field(default_factory=dict, examples=[{"signature": "ignored-by-mock"}])
    body: dict[str, Any] = Field(default_factory=dict)


class PaytmError(Exception):
    def __init__(self, status: str, code: str, msg: str, extra: dict | None = None):
        super().__init__(msg)
        self.status, self.code, self.msg, self.extra = status, code, msg, extra or {}


def head() -> dict:
    return {"responseTimestamp": str(int(time.time() * 1000)), "version": "v1", "signature": None}


def ok(body: dict | None = None, status: str = "S", code: str = "0000", msg: str = "Success") -> dict:
    return {"head": head(), "body": {"resultInfo": {"resultStatus": status, "resultCode": code, "resultMsg": msg},
                                      **(body or {})}}


def fail(err: PaytmError) -> dict:
    return ok(err.extra, err.status, err.code, err.msg)


def rupees(paise: int | None) -> str | None:
    """45000 -> '450.00' (Paytm sends amounts as rupee strings)."""
    return None if paise is None else f"{Decimal(paise) / 100:.2f}"


def to_paise(value: Any, field: str = "amount") -> int:
    """'450', '450.00', 450, {'value': '450.00', 'currency': 'INR'} -> 45000."""
    if isinstance(value, dict):
        value = value.get("value")
    try:
        d = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise PaytmError("F", "1001", f"Invalid {field}") from None
    if d <= 0:
        raise PaytmError("F", "1001", f"Invalid {field}")
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def require(body: dict, *fields: str):
    missing = [f for f in fields if body.get(f) in (None, "")]
    if missing:
        raise PaytmError("F", "1001", f"Request parameters are not valid: missing {', '.join(missing)}")


def page(body: dict, num_key: str = "pageNum", size_key: str = "pageSize", default_size: int = 20) -> tuple[int, int]:
    try:
        num = max(1, int(body.get(num_key) or body.get("pageNumber") or body.get("pageNo") or 1))
        size = min(200, max(1, int(body.get(size_key) or default_size)))
    except (TypeError, ValueError):
        raise PaytmError("F", "1001", "Invalid page parameters") from None
    return num, size
