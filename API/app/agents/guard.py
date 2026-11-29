"""Output guardrails. Rules decide; the model only phrases.

1. Numbers: every number in a model reply must come from the facts code gave it (tool results,
   the view it is narrating, or the merchant's own words). One unknown number and the reply is
   dropped for the template. This is how "every rupee figure comes from code" is enforced.
2. Phrases: words the product rules forbid ("recommended" offers, "rejected", promises).
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable

# Indian-script digits → Western digits (we show Western digits in every language).
_DIGITS = {**{chr(0x0966 + i): str(i) for i in range(10)},   # Devanagari (mr, hi)
           **{chr(0x0CE6 + i): str(i) for i in range(10)},   # Kannada
           **{chr(0x0BE6 + i): str(i) for i in range(10)}}   # Tamil
_DIGIT_TABLE = str.maketrans(_DIGITS)

# 2,300 · 1,25,000 · 450 · 13.5 · 2026  (Indian or Western grouping)
_NUMBER = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{2,3})+(?:\.\d+)?(?![\w])|(?<![\w.,])\d+(?:\.\d+)?(?![\w])")

ALWAYS_OK = set(range(0, 11))  # "2 customers", "1 step", "3 weeks": too common to demand a source

BANNED = [
    (re.compile(r"\brecommend(ed|s)?\b|\bbest (loan|offer|lender)\b|सबसे अच्छा", re.I), "recommends an offer"),
    (re.compile(r"\breject(ed|ion)?\b", re.I), "says rejected, not 'not eligible yet'"),
    (re.compile(r"\b(guarantee[ds]?|approved for)\b", re.I), "promises a loan"),
    (re.compile(r"\b(i('| ha)ve|we('| ha)ve) (paid|sent the money|transferred|refunded)\b", re.I), "claims to move money"),
]


def normalize_digits(text: str) -> str:
    return text.translate(_DIGIT_TABLE)


def numbers_in(text: str) -> list[float]:
    return [float(m.group().replace(",", "")) for m in _NUMBER.finditer(normalize_digits(text or ""))]


def allowed_numbers(*facts: Any) -> set[float]:
    """Every number that appears anywhere in the facts (dicts, lists, strings, pydantic models)."""
    out: set[float] = set()

    def walk(v: Any):
        if v is None or isinstance(v, bool):
            return
        if hasattr(v, "model_dump"):
            walk(v.model_dump(mode="json"))
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple, set)):
            for x in v:
                walk(x)
        elif isinstance(v, (int, float)):
            out.add(float(v))
        elif isinstance(v, str):
            out.update(numbers_in(v))

    for f in facts:
        if isinstance(f, str) and f[:1] in "[{":
            try:
                f = json.loads(f)
            except ValueError:
                pass  # not JSON (e.g. a dict's repr): the string scan below still finds every number
        walk(f)
    return out


def _known(n: float, allowed: set[float]) -> bool:
    if n in allowed or (n.is_integer() and int(n) in ALWAYS_OK):
        return True
    # "about ₹68,000" for 68,380 is honest rounding of a code figure, not an invented one.
    return any(a >= 1000 and n in (round(a, -2), round(a, -3)) for a in allowed)


def invented_numbers(text: str, allowed: Iterable[float]) -> list[float]:
    allowed = set(allowed)
    return [n for n in numbers_in(text) if not _known(n, allowed)]


def banned_phrases(text: str) -> list[str]:
    return [why for rx, why in BANNED if rx.search(text or "")]
