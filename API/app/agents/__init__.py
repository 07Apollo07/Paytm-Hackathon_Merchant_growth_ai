"""Saakh's AI agents. LangChain ChatOpenAI → LiteLLM proxy (LLM_BASE_URL); see llm.py.

Rule for every agent: code computes, the model phrases, guardrails check, a template catches failures.

    agent             phase  file        endpoint (under /api/ai)                 status
    money_coach       3–4    coach.py    POST merchants/{id}/ask                  ReAct + Paytm MCP + structured output
    checkout_agent    1–2    checkout.py POST merchants/{id}/checkout              ReAct + structured output; code records the sale
    stock_photo_reader 1–2   stock_photo.py POST merchants/{id}/stock-in/photo     structured output → pending bill for review
    brief_narrator    1–4    brief.py    GET  merchants/{id}/brief                first pass, to rework
    khata_listener    1      khata.py    POST merchants/{id}/khata/parse          first pass, to rework
    bill_reader       1      bill.py     POST merchants/{id}/purchase-bills/photo first pass, to rework
    device_doctor     6      device.py   POST merchants/{id}/device/doctor        first pass, to rework

Shared: runtime.py (react / say / extract, timeout, guardrail, fallback, logging), guard.py (number +
phrase guardrails), mcp_tools.py (Paytm MCP tools as LangChain tools, read-only, mid fixed),
tools.py (read-only Saakh tools).
"""

AGENTS = ["money_coach", "checkout_agent", "stock_photo_reader", "brief_narrator", "khata_listener", "bill_reader", "device_doctor"]
