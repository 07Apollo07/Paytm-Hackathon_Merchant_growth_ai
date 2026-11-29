"""One clock for the whole app.

Demo mode: the app boots at the demo date/time (2026-10-21 11:50 IST by default) and
time runs forward from there, so new rows line up with the seeded history.
Live mode: real IST time.
"""

from __future__ import annotations

import time as _time
from datetime import date, datetime, timedelta, timezone

from . import config

IST = timezone(timedelta(hours=5, minutes=30))

_boot_monotonic = _time.monotonic()
_anchor = datetime.combine(config.DEMO_DATE, config.DEMO_TIME, tzinfo=IST)


def now() -> datetime:
    if config.DEMO_MODE:
        return _anchor + timedelta(seconds=_time.monotonic() - _boot_monotonic)
    return datetime.now(IST)


def today() -> date:
    return now().date()


def ts(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def reset(to: datetime | None = None):
    """Restart the demo clock (used by the demo reset endpoint)."""
    global _boot_monotonic, _anchor
    _boot_monotonic = _time.monotonic()
    if to is not None:
        _anchor = to


def parse_dt(value: str | None, end_of_day: bool = False) -> datetime | None:
    """Accept 'YYYY-MM-DD', ISO datetimes, or epoch millis/seconds. Naive values are IST."""
    if value in (None, ""):
        return None
    v = str(value).strip()
    if v.isdigit():
        n = int(v)
        return datetime.fromtimestamp(n / 1000 if n > 10**11 else n, tz=IST)
    if len(v) == 10:
        d = date.fromisoformat(v)
        return datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=IST) if end_of_day \
            else datetime(d.year, d.month, d.day, tzinfo=IST)
    dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=IST)
