"""Brief Narrator (Phases 1–4): turns the morning brief that code computed into a short spoken
paragraph in the merchant's language, for the Soundbox and the Home screen's Speak button.

Fallback: text=None, so the app keeps its own localized brief template (lib/brief.ts).
"""

from __future__ import annotations

from ..db import tx
from ..saakh import routes as R
from ..saakh.core import shop_of
from .runtime import Run, language_name, say

AGENT = "brief_narrator"

SYSTEM = """Task: write this morning's brief for {name} of {shop}, in {lang}, in your own words.
- Sound like a warm, sharp shop assistant talking, not a list or a report. Join related points naturally.
- 3 to 5 short sentences, under 70 words; it is shown on Home and read aloud. Greet by first name with "ji".
- Cover the brief items in the order given. "weekday" is 0=Sunday..6=Saturday. "changePct" compares with
  the last 4 same weekdays. "tight_week" means money looks tight next week.
- End with one gentle suggestion taken from the items (never a new idea, never a new number)."""


async def narrate(merchant_id: str, language: str | None = None) -> tuple[Run, str]:
    with tx() as c:
        shop = shop_of(c, merchant_id)
    view = (await R.soundbox(merchant_id))["data"]
    lang = language or shop["language"]
    items = [b.model_dump(mode="json") for b in view.brief]
    run = await say(AGENT, shop_id=shop["shop_id"],
                    system=SYSTEM.format(name=shop["merchant_name"], shop=shop["shop_name"], lang=language_name(lang)),
                    user="Write the spoken brief now.", facts=[{"brief": items}], tier="fast")
    return run, lang
