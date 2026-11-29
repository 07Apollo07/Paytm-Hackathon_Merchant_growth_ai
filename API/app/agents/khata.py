"""Khata Listener (Phase 1): "Rahul, ₹450 udhaar" → {customer, amount}, before the merchant confirms.

The model only resolves who and how much. Rules then check it: the amount must be a number the
merchant actually said, and the name must be in the transcript or the shop's customer list.
Fallback: a regex parser, so voice khata works with AI off.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..db import all_, tx
from ..saakh.core import shop_of
from . import guard
from .runtime import Run, extract

AGENT = "khata_listener"

FILLER = {"udhaar", "udhar", "udhari", "उधार", "उधारी", "rupees", "rupaye", "rs", "rs.", "₹", "रुपये", "रुपए", "रु",
          "ka", "ke", "ki", "ko", "ne", "liya", "diya", "and", "the", "for", "on", "credit", "baaki", "बाकी", "का",
          "के", "की", "को", "ने", "लिया", "दिया", "चे", "ची", "ला"}


class KhataGuess(BaseModel):
    customerName: str | None = Field(description="Customer's name as the shop knows them; null if unsure")
    amount: int | None = Field(description="Whole rupees the merchant said; null if no amount was said")


SYSTEM = """You turn a shopkeeper's spoken khata (credit) note into fields. The note may be in Marathi,
Hindi, English or a mix. Known customers of this shop: {customers}.
- customerName: if the spoken name matches a known customer (first name is enough), return the known full
  name exactly. Otherwise return the name as spoken. Null if no name.
- amount: the rupee amount spoken, as an integer. Never compute or guess; null if none was said."""


def _customers(shop_id: str) -> list[str]:
    with tx() as c:
        return [r["name"] for r in all_(c, "SELECT name FROM customers WHERE shop_id = :s ORDER BY name", s=shop_id)]


def _resolve(name: str | None, known: list[str]) -> tuple[str | None, bool]:
    if not name:
        return None, False
    n = name.strip().lower()
    exact = [k for k in known if k.lower() == n]
    if exact:
        return exact[0], True
    first = [k for k in known if k.lower().split()[0] == n.split()[0]]
    return (first[0], True) if len(first) == 1 else (name.strip().title(), False)


def rule_parse(transcript: str, known: list[str]) -> tuple[str | None, int | None]:
    """No-AI parser: first number is the amount; the remaining words (minus filler) are the name."""
    text = guard.normalize_digits(transcript)
    nums = [int(n) for n in guard.numbers_in(text) if n.is_integer() and n > 0]
    words = [w for w in re.split(r"[\s,.;:!?₹]+", re.sub(r"\d[\d,]*", " ", text)) if w and w.lower() not in FILLER]
    amount = nums[0] if nums else None
    for cand in (" ".join(words[:2]), words[0] if words else ""):  # "Rahul Joshi", then "Rahul" (bhai)
        name, ok = _resolve(cand or None, known)
        if ok:
            return name, amount
    return _resolve(" ".join(words[:2]) or None, known)[0], amount


async def parse(merchant_id: str, transcript: str) -> tuple[Run, str | None, int | None, bool]:
    with tx() as c:
        shop = shop_of(c, merchant_id)
    known = _customers(shop["shop_id"])
    said = {int(n) for n in guard.numbers_in(transcript) if n.is_integer()}

    def check(g: KhataGuess) -> list[str]:
        problems = []
        if g.amount is not None and g.amount not in said:
            problems.append(f"amount {g.amount} was not said")
        if g.customerName and not (_resolve(g.customerName, known)[1]
                                   or g.customerName.split()[0].lower() in transcript.lower()):
            problems.append("name is neither said nor a known customer")
        return problems

    run = await extract(AGENT, KhataGuess, shop_id=shop["shop_id"], system=SYSTEM.format(customers=", ".join(known)),
                        content=transcript, validate=check)
    if run.data is not None:
        name, is_known = _resolve(run.data.customerName, known)
        return run, name, run.data.amount, is_known
    name, amount = rule_parse(transcript, known)
    return run, name, amount, bool(name and name in known)
