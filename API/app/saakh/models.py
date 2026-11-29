"""Response models for the Saakh API. This file IS the contract; the frontend follows it.

Conventions
- Field names are camelCase.
- Money is a rupee string with 2 decimals ("450.00"). Display only: clients never do arithmetic on it.
- Dates are YYYY-MM-DD, timestamps ISO-8601 with +05:30.
- No user-facing sentences: the server sends kinds/keys plus values; clients render localized templates.
- Every response is wrapped as {"data": <model>, "source": "local_mock"}.
"""

from __future__ import annotations

from typing import Generic, Literal, TypeVar, Union

from pydantic import BaseModel, Field

T = TypeVar("T")
Money = str


class Envelope(BaseModel, Generic[T]):
    data: T
    source: Literal["mcp", "local_mock"] = "local_mock"


class Ok(BaseModel):
    ok: bool = True
    id: str | None = None


# ------------------------------------------------------------------ shared

class DeviceStatus(BaseModel):
    state: Literal["working", "needs_attention", "offline"]


class ShopHeader(BaseModel):
    merchantId: str
    shopId: str
    merchantName: str
    displayName: str
    shopName: str
    area: str
    city: str
    device: DeviceStatus


class MerchantSummary(BaseModel):
    merchantId: str
    alias: str | None = Field(None, description="Stable demo alias usable in place of merchantId (sunita, raju)")
    merchantName: str
    shopName: str
    segment: Literal["entry_level", "small", "mid_large", "online", "omni"]
    deviceType: Literal["qr", "soundbox", "edc", "gateway", "multi"]
    area: str
    language: str


class FakePaymentAlert(BaseModel):
    id: str
    amount: Money
    claimedAt: str
    alertTime: str
    paytmOrderId: str | None


class Eligible(BaseModel):
    status: Literal["eligible"] = "eligible"
    upTo: Money
    lendersChecked: int
    offersMatched: int
    nextLevel: Money | None
    meterPct: int = Field(description="0-100: today's limit as a share of the next level")


class HistoryMonthsReason(BaseModel):
    kind: Literal["history_months"] = "history_months"
    have: int
    need: int


class LowSalesReason(BaseModel):
    kind: Literal["low_daily_sales"] = "low_daily_sales"
    need: Money


class NotEligibleYet(BaseModel):
    status: Literal["not_eligible_yet"] = "not_eligible_yet"
    reason: Union[HistoryMonthsReason, LowSalesReason] = Field(discriminator="kind")
    checkAgainOn: str | None


Eligibility = Union[Eligible, NotEligibleYet]


class GrowNudge(BaseModel):
    extraPerDay: Money
    targetUpTo: Money
    weeks: int
    progressPct: int
    estimate: bool = True


# ------------------------------------------------------------------ home

class BriefSales(BaseModel):
    kind: Literal["sales"] = "sales"
    amount: Money
    changePct: int
    weekday: int = Field(description="0 = Sunday … 6 = Saturday")


class BriefLowStock(BaseModel):
    kind: Literal["low_stock"] = "low_stock"
    item: str
    qty: int


class BriefKhata(BaseModel):
    kind: Literal["khata"] = "khata"
    customers: int
    amount: Money


class BriefFestival(BaseModel):
    kind: Literal["festival"] = "festival"
    festival: str
    days: int


class BriefExpiry(BaseModel):
    kind: Literal["expiry"] = "expiry"
    items: list[str]
    days: int
    discountPct: int


class BriefTightWeek(BaseModel):
    kind: Literal["tight_week"] = "tight_week"


BriefItem = Union[BriefSales, BriefLowStock, BriefKhata, BriefFestival, BriefExpiry, BriefTightWeek]


class BillToReviewCard(BaseModel):
    billId: str
    distributor: str
    flag: Literal["price_rise", "missed_scheme"] | None


class KhataCard(BaseModel):
    totalOwed: Money
    customers: int


class ReorderCard(BaseModel):
    draftId: str
    distributor: str
    festival: str | None


class ForecastCard(BaseModel):
    tightWeek: bool
    reason: Literal["rent_and_bill", "rent", "bill"] | None


class HomeCards(BaseModel):
    billToReview: BillToReviewCard | None
    khata: KhataCard
    reorder: ReorderCard | None
    forecast: ForecastCard


class HomeView(BaseModel):
    shop: ShopHeader
    fakePaymentAlerts: list[FakePaymentAlert]
    brief: list[BriefItem]
    cards: HomeCards
    loan: Eligibility


# ------------------------------------------------------------------ stock & purchase bills

class StockItem(BaseModel):
    id: str
    name: str
    category: str | None
    unit: str
    qtyOnHand: int
    reorderLevel: int
    lowStock: bool
    arrivingQty: int = Field(0, description="Units on distributor bills awaiting review")
    expiresInDays: int | None
    changed: bool = Field(False, description="Changed by the bill confirmed in the last 15 minutes")
    barcode: str | None = Field(None, description="Barcode printed on the item (demo: synthetic, per shop)")


class ExpiringItem(BaseModel):
    stockItemId: str
    name: str
    qtyOnHand: int
    expiresInDays: int
    suggestedDiscountPct: int
    repeatCustomersOptedIn: int


class BillToReview(BaseModel):
    billId: str
    distributor: str
    billDate: str


class StockView(BaseModel):
    items: list[StockItem]
    expiring: list[ExpiringItem]
    billsToReview: list[BillToReview]


class BillLine(BaseModel):
    id: str
    name: str
    qty: int
    freeQty: int
    unitCost: Money
    lineTotal: Money
    unclear: bool
    unclearReason: str | None


class PriceRiseFlag(BaseModel):
    kind: Literal["price_rise"] = "price_rise"
    item: str
    deltaPerUnit: Money
    previousUnitCost: Money
    unit: str


class MissedSchemeFlag(BaseModel):
    kind: Literal["missed_scheme"] = "missed_scheme"
    item: str
    scheme: str
    missingQty: int


BillFlag = Union[PriceRiseFlag, MissedSchemeFlag]


class BillReviewView(BaseModel):
    billId: str
    distributor: str
    billNo: str | None
    billDate: str
    total: Money
    photoUrl: str | None
    lines: list[BillLine]
    flags: list[BillFlag]
    reviewed: bool


class ConfirmBillBody(BaseModel):
    lines: dict[str, int] = Field(default_factory=dict, description="lineId -> corrected qty (omit to accept)")


# ------------------------------------------------------------------ khata

class KhataCustomer(BaseModel):
    entryId: str
    customerId: str | None
    name: str
    amount: Money
    daysOwed: int
    optedIn: bool
    nextReminderAllowedOn: str | None


class LastHeard(BaseModel):
    transcript: str
    customerName: str
    amount: Money
    confirmationSent: bool


class ReminderDraft(BaseModel):
    entryId: str
    customerName: str
    amount: Money
    shopName: str
    paymentLinkUrl: str


class KhataView(BaseModel):
    totalOwed: Money
    recoveredThisMonth: Money
    customers: list[KhataCustomer]
    lastHeard: LastHeard | None
    reminderDraft: ReminderDraft | None


class KhataEntryBody(BaseModel):
    customerName: str = Field(min_length=1, max_length=60)
    amount: int = Field(gt=0, le=100000, description="Whole rupees")
    source: Literal["voice", "tap"] = "tap"


# ------------------------------------------------------------------ reorder

class ReorderLine(BaseModel):
    stockItemId: str
    name: str
    packSize: str
    packs: int
    units: int
    estCost: Money


class ReorderDistributor(BaseModel):
    name: str
    vpa: str | None
    vpaValid: bool


class ReorderView(BaseModel):
    draftId: str
    festival: str | None
    daysToFestival: int | None
    distributor: ReorderDistributor
    lines: list[ReorderLine]
    estimatedTotal: Money
    status: Literal["pending", "sent"]


# ------------------------------------------------------------------ checkout (barcode cart)

PaymentMode = Literal["paytm_upi", "cash", "card", "other_upi", "khata"]
CartWarning = Literal["unknown_barcode", "stock_below_zero", "low_stock_after_sale"]
SaleWarning = Literal["stock_below_zero", "low_stock_after_sale"]


class CartLineIn(BaseModel):
    barcode: str = Field(min_length=1, max_length=64)
    qty: int = Field(gt=0, le=500)


class CartPriceBody(BaseModel):
    lines: list[CartLineIn] = Field(min_length=1, max_length=100)


class PricedLine(BaseModel):
    barcode: str
    stockItemId: str | None = Field(description="Null = this barcode isn't in the shop's stock")
    name: str | None
    unit: str | None
    qty: int
    unitPrice: Money | None
    lineTotal: Money | None
    qtyOnHand: int | None
    warning: CartWarning | None


class CartView(BaseModel):
    lines: list[PricedLine] = Field(description="Duplicate barcodes merged, in first-scanned order")
    total: Money = Field(description="Known lines only")
    unknownBarcodes: list[str]


class SaleLineIn(BaseModel):
    stockItemId: str
    qty: int = Field(gt=0, le=500)


class SaleBody(BaseModel):
    cartId: str = Field(min_length=8, max_length=64, description="One id per cart; a repeat answers 409")
    lines: list[SaleLineIn] = Field(min_length=1, max_length=100)
    paymentMode: PaymentMode
    customerId: str | None = Field(None, description="Required for khata")
    source: Literal["button", "agent"] = "button"


class SoldItem(BaseModel):
    stockItemId: str
    name: str
    qtyOnHand: int
    lowStock: bool


class SaleResult(BaseModel):
    billId: str
    total: Money
    items: list[SoldItem]
    warnings: list[SaleWarning]


class CustomerSummary(BaseModel):
    id: str
    name: str
    optedIn: bool


# ------------------------------------------------------------------ money

class CashFlowDay(BaseModel):
    date: str
    expectedSales: Money
    knownBills: Money
    net: Money
    tight: bool
    note: Literal["rent", "distributor_bill"] | None


class PnlCategory(BaseModel):
    category: str
    revenue: Money
    marginPct: int


class Pnl(BaseModel):
    fromDate: str
    toDate: str
    revenueIn: Money
    costOut: Money
    stockValue: Money
    cashSalesIncluded: Money | None
    categories: list[PnlCategory]


class LimitReason(BaseModel):
    kind: Literal["steady_daily_sales", "months_on_paytm", "khata_recovery", "digital_share", "bill_regularity"]
    strength: Literal["strong", "estimate"]
    value: int


class CreditHealth(BaseModel):
    standing: Literal["good", "fair", "building"]
    improvements: list[Literal["pay_bills_on_time", "more_qr_payments", "recover_khata", "keep_soundbox_on"]]


class MoneyView(BaseModel):
    cashFlow: list[CashFlowDay]
    pnl: Pnl
    eligibility: Eligibility
    reasons: list[LimitReason]
    nudge: GrowNudge | None
    creditHealth: CreditHealth


class CashSalesBody(BaseModel):
    amount: int = Field(ge=0, le=10_000_000, description="Whole rupees of cash sales in the P&L period")


# ------------------------------------------------------------------ offers

class Term(BaseModel):
    value: int
    unit: Literal["days", "months"]


class Repayment(BaseModel):
    amount: Money
    per: Literal["day", "week", "month"]


class BorrowingCheck(BaseModel):
    flag: bool
    sharePctOfDailyIncome: int


class Offer(BaseModel):
    """RBI Digital Lending Directions: these 7 facts, in this order, for every lender."""
    id: str
    lender: str
    amount: Money
    term: Term
    apr: str
    repayment: Repayment
    penalCharges: str
    kfsUrl: str
    handoffUrl: str
    status: Literal["matching", "viewing", "handed_off"]
    borrowingCheck: BorrowingCheck


class MonthsOnPaytm(BaseModel):
    kind: Literal["months_on_paytm"] = "months_on_paytm"
    need: int
    have: int


class MinDailySales(BaseModel):
    kind: Literal["min_daily_sales"] = "min_daily_sales"
    need: Money


class UnmatchedLender(BaseModel):
    lender: str
    reason: Union[MonthsOnPaytm, MinDailySales] = Field(discriminator="kind")


class OffersView(BaseModel):
    eligibility: Eligibility
    offers: list[Offer] = Field(description="Sorted by the server: lowest APR first. Never re-sort or highlight.")
    unmatched: list[UnmatchedLender]
    nudge: GrowNudge | None


# ------------------------------------------------------------------ device

class LastAnnounced(BaseModel):
    amount: Money
    at: str


class Device(BaseModel):
    id: str
    type: Literal["soundbox", "edc"]
    state: Literal["working", "needs_attention", "offline"]
    batteryPct: int | None
    network: Literal["good", "weak", "none"]
    announcements: Literal["on", "silent"]
    volumePct: int | None
    lastPaymentAnnounced: LastAnnounced | None
    ticketId: str | None


class ValueReport(BaseModel):
    month: str
    digitalSales: Money
    payments: int
    deviceFee: Money | None
    eligibilityEffect: Money | None


class DeviceView(BaseModel):
    device: Device
    fixSteps: list[Literal["charge", "volume_up", "move_near_window", "restart"]]
    valueReport: ValueReport


# ------------------------------------------------------------------ soundbox & whatsapp

class SoundboxEvent(BaseModel):
    id: str
    type: Literal["payment_received", "fake_payment", "low_battery"]
    amount: Money | None
    at: str


class SoundboxView(BaseModel):
    shop: ShopHeader
    events: list[SoundboxEvent]
    brief: list[BriefItem]


class TextMessage(BaseModel):
    id: str
    sender: Literal["merchant", "saakh"]
    kind: Literal["text"] = "text"
    text: str


class VoiceMessage(BaseModel):
    id: str
    sender: Literal["merchant", "saakh"]
    kind: Literal["voice"] = "voice"
    durationSec: int
    transcript: str


class EligibilityMessage(BaseModel):
    id: str
    sender: Literal["saakh"] = "saakh"
    kind: Literal["eligibility"] = "eligibility"
    eligibility: Eligibility


ChatMessage = Union[TextMessage, VoiceMessage, EligibilityMessage]


class WhatsAppMerchant(BaseModel):
    name: str
    kind: str
    area: str


class WhatsAppView(BaseModel):
    merchant: WhatsAppMerchant
    conversationLanguage: str
    alertsOn: bool
    messages: list[ChatMessage]


# ------------------------------------------------------------------ console

class ConsoleKpis(BaseModel):
    merchantsWatched: int
    segments: int
    khataRecovered: Money
    billAlertsPct: int
    devicesSilent: int
    devicesRevivedPct: int
    offersHandedOff: int


class ConsoleSegment(BaseModel):
    segment: str
    name: str
    device: str
    merchants: int
    avgDailySales: Money
    digitalSharePct: int | None = Field(description="Null where Saakh has no cash data for the segment")
    offersViewed: int


class ConsoleCase(BaseModel):
    id: str
    shopName: str
    area: str
    kind: Literal["offer_question", "device_silent", "fake_payment"]
    detail: dict = Field(description="Values for the client's template, e.g. {hours: 52} or {amount: '340.00'}")
    action: Literal["open_case", "call_merchant"]
    urgent: bool


class SafetyEvent(BaseModel):
    id: str
    text: str
    outcome: Literal["masked", "rejected", "blocked"]


class ConsoleSafety(BaseModel):
    guardrailActions: int
    inventedNumbersCaught: int
    evalPassRatePct: int | None
    mcpToolCalls: int
    events: list[SafetyEvent]


class ConsoleView(BaseModel):
    periodDays: int
    kpis: ConsoleKpis
    segments: list[ConsoleSegment]
    cases: list[ConsoleCase]
    safety: ConsoleSafety


# ------------------------------------------------------------------ AI agents (/api/ai, app/agents)
# AgentReply.text is the one place the API sends a sentence: model-written, then checked by the
# number guardrail. When it is null the client renders its own localized template, as before.

AgentSource = Literal["ai", "template"]
FallbackReason = Literal["ai_off", "timeout", "error", "guardrail", "unparsed"]


class AgentReply(BaseModel):
    agent: str
    text: str | None = Field(description="Null = render your own template from the structured data")
    language: str
    source: AgentSource
    fallbackReason: FallbackReason | None = None


class AiStatus(BaseModel):
    enabled: bool
    reachable: bool | None = Field(description="Null when AI is off; else whether LiteLLM answered /models")
    models: dict[str, str]
    agents: list[str]


class AskBody(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    language: str | None = Field(None, description="mr, hi, en, kn, ta. Default: the merchant's language")
    channel: Literal["app", "whatsapp", "soundbox"] = "app"


class CoachReply(BaseModel):
    """Money Coach (ReAct agent) answer. topic/screen are null when the fallback answered."""
    reply: AgentReply
    topic: Literal["loan", "sales", "settlement", "refund", "khata", "stock", "device", "other"] | None
    screen: Literal["home", "money", "offers", "khata", "stock", "device"] | None = Field(
        description="The app screen with the details; the client may show an Open button")
    toolsUsed: list[str] = Field(description="Paytm MCP / Saakh tools the agent called, in order")


class KhataParseBody(BaseModel):
    transcript: str = Field(min_length=1, max_length=300)


class KhataParsed(BaseModel):
    customerName: str | None
    amount: int | None = Field(description="Whole rupees, always a number the merchant said")
    knownCustomer: bool
    source: AgentSource
    fallbackReason: FallbackReason | None = None


class DeviceDoctorBody(BaseModel):
    message: str | None = Field(None, max_length=300, description="What the merchant said, if anything")
    triedSteps: list[Literal["charge", "volume_up", "move_near_window", "restart"]] = []
    language: str | None = None


class DeviceDoctorReply(BaseModel):
    nextStep: Literal["charge", "volume_up", "move_near_window", "restart"] | None
    ticketId: str | None = Field(description="Set once every step was tried and the device still isn't working")
    reply: AgentReply


class BillPhotoBody(BaseModel):
    imageBase64: str = Field(min_length=16, description="The bill photo, base64 (no data: prefix)")
    mimeType: Literal["image/jpeg", "image/png", "image/webp"] = "image/jpeg"


class BillPhotoResult(BaseModel):
    billId: str = Field(description="Open /purchase-bills/{billId}: nothing touches stock until confirmed")
    lines: int
    unclearLines: int
    source: AgentSource
    fallbackReason: FallbackReason | None = None


CheckoutWarning = Literal["unknown_barcode", "stock_below_zero", "low_stock_after_sale", "customer_not_found",
                          "payment_unclear"]


class CheckoutBody(BaseModel):
    cartId: str = Field(min_length=8, max_length=64)
    lines: list[CartLineIn] = Field(min_length=1, max_length=100)
    note: str | None = Field(None, max_length=200, description='What the merchant said, e.g. "Rahul, udhaar"')
    language: str | None = None


class CheckoutPlanOut(BaseModel):
    paymentMode: PaymentMode | None
    customerId: str | None
    customerName: str | None
    warnings: list[CheckoutWarning]


class CheckoutResult(BaseModel):
    """Checkout agent. sale=null means nothing was recorded: finish with the Checkout button."""
    plan: CheckoutPlanOut | None
    sale: SaleResult | None
    reply: AgentReply
