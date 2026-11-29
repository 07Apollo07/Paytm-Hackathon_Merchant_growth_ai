"""AI endpoints, mounted at /api/ai. Every one answers even with AI off (source = "template")."""

from __future__ import annotations

import base64
import binascii

from fastapi import APIRouter, HTTPException

from .. import config
from ..saakh import models as M
from ..saakh.engines import SaleError
from ..saakh.routes import sale_model
from ..db import one, tx
from ..saakh.core import env
from . import AGENTS, bill, brief, checkout, coach, device, khata, llm, stock_photo
from .runtime import Run

router = APIRouter(prefix="/ai", tags=["AI"])
E = M.Envelope


def reply(run: Run, language: str) -> M.AgentReply:
    return M.AgentReply(agent=run.agent, text=run.text, language=language, source=run.source,
                        fallbackReason=run.reason)


@router.get("/status", response_model=E[M.AiStatus])
async def status():
    """Whether agents use the model or their fallbacks, and which LiteLLM aliases they call."""
    return env(M.AiStatus(enabled=llm.enabled(), reachable=await llm.ping() if llm.enabled() else None,
                          models={"chat": config.LLM_MODEL, "fast": config.LLM_MODEL_FAST,
                                  "vision": config.LLM_MODEL_VISION},
                          agents=list(AGENTS)))


@router.get("/merchants/{merchant_id}/brief", response_model=E[M.AgentReply])
async def spoken_brief(merchant_id: str, language: str | None = None):
    """Brief Narrator: the morning brief as one spoken paragraph. text=null → use the app's template."""
    run, lang = await brief.narrate(merchant_id, language)
    return env(reply(run, lang))


@router.post("/merchants/{merchant_id}/ask", response_model=E[M.CoachReply])
async def ask(merchant_id: str, body: M.AskBody):
    """Money Coach (ReAct): answers from read-only Paytm MCP tools and Saakh tools, as structured output."""
    run, lang = await coach.ask(merchant_id, body.question, body.language, body.channel)
    return env(M.CoachReply(reply=reply(run, lang), topic=run.data.topic if run.data else None,
                            screen=run.data.screen if run.data else None, toolsUsed=run.tools_used))


@router.post("/merchants/{merchant_id}/khata/parse", response_model=E[M.KhataParsed])
async def parse_khata(merchant_id: str, body: M.KhataParseBody):
    """Khata Listener: spoken note → customer + amount, for the merchant to confirm. Saves nothing;
    the app then calls POST /merchants/{id}/khata/entries with source='voice'."""
    run, name, amount, known = await khata.parse(merchant_id, body.transcript)
    return env(M.KhataParsed(customerName=name, amount=amount, knownCustomer=known, source=run.source,
                             fallbackReason=run.reason))


@router.post("/merchants/{merchant_id}/device/doctor", response_model=E[M.DeviceDoctorReply])
async def device_doctor(merchant_id: str, body: M.DeviceDoctorBody):
    """Device Doctor: next fix step for a Soundbox / EDC; raises a ticket after every step was tried."""
    run, step, ticket, lang = await device.next_step(merchant_id, list(body.triedSteps), body.message, body.language)
    return env(M.DeviceDoctorReply(nextStep=step, ticketId=ticket, reply=reply(run, lang)))


def _check_photo(body: M.BillPhotoBody):
    try:
        raw = base64.b64decode(body.imageBase64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "imageBase64 is not valid base64")
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(413, "photo is larger than 8 MB")


@router.post("/merchants/{merchant_id}/purchase-bills/photo", response_model=E[M.BillPhotoResult])
async def bill_photo(merchant_id: str, body: M.BillPhotoBody):
    """Bill Reader: photo → a pending bill for review. Stock changes only on /purchase-bills/{id}/confirm."""
    _check_photo(body)
    run, out = await bill.read(merchant_id, body.imageBase64, body.mimeType)
    if not out:
        raise HTTPException(503, "could not read the bill and there is no saved bill to show")
    return env(M.BillPhotoResult(billId=out["billId"], lines=out["lines"], unclearLines=out["unclear"],
                                 source=run.source, fallbackReason=run.reason))


@router.post("/merchants/{merchant_id}/checkout", response_model=E[M.CheckoutResult])
async def agent_checkout(merchant_id: str, body: M.CheckoutBody):
    """Checkout Agent: payment mode + customer from the merchant's note; code records the sale.
    sale=null → nothing recorded (unclear, unknown barcode, AI off): finish with POST /merchants/{id}/sales."""
    try:
        run, plan, sale, lang = await checkout.checkout(merchant_id, body.cartId,
                                                        [(x.barcode, x.qty) for x in body.lines], body.note,
                                                        body.language)
    except SaleError as err:
        raise HTTPException(err.status, str(err))
    name = None
    if plan and plan.customerId:
        with tx() as c:
            name = (one(c, "SELECT name FROM customers WHERE id = :c", c=plan.customerId) or {}).get("name")
    return env(M.CheckoutResult(
        plan=M.CheckoutPlanOut(paymentMode=plan.paymentMode, customerId=plan.customerId, customerName=name,
                               warnings=plan.warnings) if plan else None,
        sale=sale_model(sale) if sale else None, reply=reply(run, lang)))


@router.post("/merchants/{merchant_id}/stock-in/photo", response_model=E[M.BillPhotoResult])
async def stock_in_photo(merchant_id: str, body: M.BillPhotoBody):
    """Stock Photo Reader: photo of the goods → a pending stock-in bill for review (no distributor, last
    purchase rates). 503 when nothing could be read: use the distributor receipt instead."""
    _check_photo(body)
    run, out = await stock_photo.read(merchant_id, body.imageBase64, body.mimeType)
    if not out:
        raise HTTPException(503, "could not read the photo")
    return env(M.BillPhotoResult(billId=out["billId"], lines=out["lines"], unclearLines=out["unclear"],
                                 source=run.source, fallbackReason=run.reason))
