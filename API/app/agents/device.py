"""Device Doctor (Phase 6, the hardware debugger): walks the merchant through fixing a silent or weak
Soundbox / card machine one step at a time, then raises a support ticket if nothing worked.

Rules decide: which steps apply (routes.device), their order, and when to raise the ticket. The model
only explains the current step in the merchant's language and reacts to what they said.
Fallback: text=None, so the app shows its localized step card (fixSteps keys).
"""

from __future__ import annotations

from .. import clock
from ..db import tx, update
from ..saakh import routes as R
from ..saakh.core import event, shop_of
from .runtime import Run, language_name, say

AGENT = "device_doctor"

STEP_HELP = {
    "charge": "put the Soundbox on its charger for 15 minutes; the light turns green when charged",
    "volume_up": "press the + button until it says the volume level out loud",
    "move_near_window": "move it near the door or a window where the phone shows more network bars",
    "restart": "hold the power button for 5 seconds, wait, then switch it on again",
}

SYSTEM = """Task: you are helping {name} fix their {device} at {shop}, in {lang}. Rules already chose
what to say next; you only explain it kindly.
- If next_step is set: in 2 or 3 short sentences, acknowledge what they said (if anything) and explain
  next_step using how_to. Ask them to tell you if it worked.
- If ticket_id is set: say every step was tried, a Paytm engineer ticket is raised with that ID, and
  payments still reach their account even while the speaker is silent.
- If both are empty: the device looks fine; say so in one sentence."""


async def next_step(merchant_id: str, tried: list[str], message: str | None,
                    language: str | None = None) -> tuple[Run, str | None, str | None, str]:
    with tx() as c:
        shop = shop_of(c, merchant_id)
    view = (await R.device(merchant_id))["data"]
    lang = language or shop["language"]
    remaining = [s for s in view.fixSteps if s not in tried]
    step = remaining[0] if remaining else None
    ticket = view.device.ticketId
    if not step and view.fixSteps and not ticket:  # every step tried, still broken: raise a ticket
        ticket = f"PTM-SB-{clock.now():%y%m%d}-{view.device.id[:4].upper()}"
        with tx() as c:
            update(c, "device_health", {"id": view.device.id}, {"ticket_id": ticket})
            event(c, shop["shop_id"], "app", "device_ticket_raised", {"deviceId": view.device.id, "ticketId": ticket,
                                                                       "triedSteps": tried})
    if step is None and not view.fixSteps:
        ticket = None
    facts = [{"device": view.device.model_dump(mode="json"), "next_step": step,
              "how_to": STEP_HELP.get(step or ""), "tried_steps": tried, "ticket_id": ticket}]
    system = SYSTEM.format(name=shop["merchant_name"].split()[0], device=view.device.type, shop=shop["shop_name"],
                           lang=language_name(lang))
    run = await say(AGENT, shop_id=shop["shop_id"], system=system, tier="fast", facts=facts,
                    user=f"Merchant said: {message}" if message else "Merchant opened the device screen.")
    return run, step, ticket, lang

