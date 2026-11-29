Here's the full feature list in seven phases. Each phase uses the data or features from the one before it, and the morning brief gets richer as you go. Features marked **New** are from your list; the rest are already in the plan.

**Phase 0: Foundation** (nothing visible to the merchant, but everything depends on it)
- LiteLLM gateway with guardrails, model routing, read-only MCP tools and Langfuse evals
- Synthetic data for Sunita and Raju: Paytm collections, settlements, Soundbox events, bills, khata
- Event bus, consent records, and the merchant/shop/stock/customer data model

**Phase 1: Know the shop** (captures the shop's data)
- **Inventory management for brick-and-mortar stores** (New). Stock-in comes from bill photos, stock-out from sales and manual entry, with low-stock flags. This turns the existing "bill photo to stock" into a full inventory module.
- Bill photo to stock, with price-rise and missed-scheme alerts
- Voice khata, with WhatsApp confirmation and reminders carrying a Paytm link
- Daily hisaab, spoken at closing
- **Morning brief on the phone** (New, alongside the Soundbox version). Version 1 covers yesterday's sales, low stock and who owes money.

**Phase 2: Smarter stock** (needs Phase 1 inventory)
- **GS1 barcode scanner** (New). Scan at stock-in to record product, batch and expiry.
- **Expiring-items view** (New). Shows what expires in the next 7, 15 or 30 days.
- **Discount suggestions on items nearing expiry** (New). Suggests a discount size and offers to tell repeat customers on WhatsApp, sent only after the merchant approves.
- Reorder drafts, sent to the distributor only after approval
- Brief adds: "Bread and curd expire in 2 days, try 15% off"

**Phase 3: See the money** (needs Phase 1 and 2 sales, bill costs and stock value)
- **Profit and loss visual, Virtonomics-style** (New). Shows money in, money out, stock value and margin by category.
- **Investment what-if** (New). For example, "Buy a second fridge for ₹25,000: payback in about 5 months, based on your cold-drink sales."
- Cash-flow forecast
- Nearby benchmark
- Brief adds: "Next week looks tight"

**Phase 4: Credit** (needs Phase 3 cash flow and P&L)
- Credit health coach
- Loan module: eligibility, matching offers side by side, and the existing nudge on how to reach a higher offer
- **Loan nudge** (New). Brings that existing nudge into the brief and the home screen.
- **Loan impact agent** (New). Before choosing an offer, shows what its repayment does to cash flow and profit, using the Phase 3 model. Merge it with the over-borrowing check so the two aren't separate features.
- Insurance nudge

**Phase 5: Grow with context** (needs stock, money and customer data)
- **Seasonal trend agent with news and current affairs** (New). Uses festivals, weather, local events and price news to suggest what to stock, discount or push. Its suggestions feed the reorder drafts, discounts and brief.
- Festival reorder
- Repeat customers and win-back
- Soundbox loyalty
- Online catalog

**Phase 6: Protect and support**
- Fake payment guard
- **Intermediate holding for the cab issue** (New). Placement depends on your answer below.
- **Paytm hardware debugger agent** (New). Diagnoses a Soundbox or EDC (battery, network, silent announcements, volume), walks the merchant through a fix, and raises a ticket if that doesn't work. This upgrades the existing Device health feature.
- Voice support agent
- Value report
- Right-device suggestion

**Phase 7: Paytm's side** (reads from everything above)
- Merchant health console
- Area intelligence, now including expiry waste and seasonal demand by area
- Device win-back, fed by the debugger agent

**Demo cut line:** to keep it at about 3 minutes, demo Phases 0–4, the fake payment guard and the console fully. Demo one new item from each later phase: the expiry scan with a discount, and the hardware debugger. Show the rest on a roadmap slide.

**Needs your call**
1. **Cab issue:** I don't know what happened with the cab, so tell me the story. If "intermediate holding" means Saakh holds money until something is confirmed, that clashes with our rule that Saakh never moves money. Holding funds is also a regulated payment-aggregator activity. A version that stays within the rule would be "hold the confirmation, not the money": flag the payment until settlement is verified. That would make it an extension of the fake payment guard.
GS1 expiry: most packaged goods in Indian kiranas carry a plain EAN-13 barcode. That only identifies the product and has no expiry date. Expiry and batch are only encoded in GS1 DataMatrix or GS1-128 codes, mostly on medicines and some branded goods. So we need a fallback: the photo reads the printed expiry date, or the merchant confirms it once at stock-in.
P&L accuracy: Paytm only sees Paytm collections, not cash or other UPI apps. The P&L has to be labelled "from your Paytm sales and bills", with an optional cash-sales entry, or it will understate income.
News source: the seasonal agent needs a real news feed behind an MCP tool. Its suggestions have to show sources and go through the guardrails so it doesn't invent events.

Once you answer these, I can update the build plan, CLAUDE.md, DESIGN.md and the deck to match.

Want me to put this on a Whiteboard?