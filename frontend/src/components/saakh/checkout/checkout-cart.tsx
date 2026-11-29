"use client"

import { useEffect, useRef, useState, useTransition } from "react"
import { MicIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Field, FieldLabel } from "@/components/ui/field"
import { BarcodeScanner } from "@/components/saakh/checkout/barcode-scanner"
import { agentCheckout, checkoutSale, priceCart } from "@/lib/actions"
import { formatINR } from "@/lib/format"
import { useCartStore } from "@/stores/cart"
import { useI18n } from "@/i18n/client"
import type { CartView, CheckoutWarning, CustomerSummary, PaymentMode } from "@/types/api"

const MODES: PaymentMode[] = ["cash", "paytm_upi", "card", "other_upi", "khata"]
const VOICE_LANG = { en: "en-IN", mr: "mr-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" } as const

type Recognition = {
  lang: string
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onend: (() => void) | null
  onerror: (() => void) | null
  start: () => void
  stop: () => void
}

const selectClass =
  "h-11 w-full rounded-md border bg-background px-3 text-body focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"

/**
 * Checkout (barcode cart): scan → priced lines from the API → Checkout (button) or Let Saakh check
 * out (checkout agent). Both record the sale through the same API step; Saakh moves no money.
 */
export function CheckoutCart({
  items,
  customers,
}: {
  items: { id: string; name: string; barcode: string }[]
  customers: CustomerSummary[]
}) {
  const { t, locale } = useI18n()
  const { cartId, lines, add, setQty, remove, clear } = useCartStore()
  // Prices are tied to the exact lines they were computed for: a stale price list must never be
  // checked out against a different cart (e.g. right after clear() and a new scan).
  const cartKey = JSON.stringify(lines)
  const [lastPriced, setPriced] = useState<{ key: string; view: CartView } | null>(null)
  const priced = lines.length && lastPriced ? lastPriced.view : null
  const [pricing, startPricing] = useTransition()
  const [busy, setBusy] = useState(false)
  const [typed, setTyped] = useState("")
  const [mode, setMode] = useState<PaymentMode>("cash")
  const [customerId, setCustomerId] = useState("")
  const [note, setNote] = useState("")
  const [listening, setListening] = useState(false)
  const [agentWarnings, setAgentWarnings] = useState<string[]>([])
  const seq = useRef(0)
  const rec = useRef<Recognition | null>(null)

  // Prices and the total always come from the API.
  useEffect(() => {
    const mine = ++seq.current
    if (lines.length === 0) return
    startPricing(async () => {
      const r = await priceCart(lines)
      if (mine !== seq.current) return
      if (r.ok) setPriced({ key: JSON.stringify(lines), view: r.data })
      else toast.error(t("errors.action"))
    })
  }, [lines, t])

  const inSync = !pricing && priced !== null && lastPriced?.key === cartKey
  const hasUnknown = (priced?.unknownBarcodes.length ?? 0) > 0
  const canCheckout = inSync && !hasUnknown && !busy

  function done(message: string) {
    toast.success(message)
    clear()
    setNote("")
    setCustomerId("")
    setAgentWarnings([])
  }

  async function onCheckout() {
    if (!priced || !canCheckout) return
    setBusy(true)
    const r = await checkoutSale({
      cartId,
      paymentMode: mode,
      customerId: mode === "khata" ? customerId || null : null,
      lines: priced.lines.map((l) => ({ stockItemId: l.stockItemId!, qty: l.qty })),
    })
    setBusy(false)
    if (r.ok) done(t("checkout.saleRecorded"))
    else toast.error(r.error === "not_allowed" ? t("checkout.alreadyDone") : r.error === "invalid" ? t("errors.invalid") : t("errors.action"))
  }

  async function onAgent() {
    if (!inSync || busy) return
    setBusy(true)
    const r = await agentCheckout({ cartId, lines, note: note || null, language: locale })
    setBusy(false)
    if (!r.ok) {
      toast.error(r.error === "not_allowed" ? t("checkout.alreadyDone") : t("errors.action"))
      return
    }
    const { sale, plan, reply } = r.data
    if (sale) {
      done(reply.text ?? t("checkout.saleRecorded"))
      return
    }
    const warns = (plan?.warnings ?? []).filter((w): w is CheckoutWarning => w !== "low_stock_after_sale")
    setAgentWarnings([reply.text ?? t("checkout.agentDidNot"), ...warns.map((w) => t(`checkout.agentWarn.${w}`))])
    if (plan?.paymentMode) setMode(plan.paymentMode)
    if (plan?.customerId) setCustomerId(plan.customerId)
  }

  function listen() {
    const w = window as unknown as { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition }
    const Ctor = w.SpeechRecognition ?? w.webkitSpeechRecognition
    if (!Ctor) return
    const r = new Ctor()
    r.lang = VOICE_LANG[locale]
    r.onresult = (e) => setNote(e.results[0]?.[0]?.transcript ?? "")
    r.onend = () => setListening(false)
    r.onerror = () => setListening(false)
    rec.current = r
    setListening(true)
    r.start()
  }

  return (
    <div className="flex flex-col gap-3">
      <BarcodeScanner onCode={add} />

      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          add(typed)
          setTyped("")
        }}
      >
        <Field className="flex-1">
          <FieldLabel htmlFor="typed-barcode">{t("checkout.typeBarcode")}</FieldLabel>
          <Input id="typed-barcode" inputMode="numeric" autoComplete="off" maxLength={64} value={typed}
                 onChange={(e) => setTyped(e.target.value)} />
        </Field>
        <Button type="submit" variant="secondary" disabled={!typed.trim()}>{t("checkout.add")}</Button>
      </form>

      <Field>
        <FieldLabel htmlFor="pick-item">{t("checkout.pickFromStock")}</FieldLabel>
        <select id="pick-item" className={selectClass} value="" onChange={(e) => e.target.value && add(e.target.value)}>
          <option value="">{t("checkout.pickPlaceholder")}</option>
          {items.map((i) => <option key={i.id} value={i.barcode}>{i.name}</option>)}
        </select>
      </Field>

      <section aria-labelledby="cart-heading" aria-busy={pricing} className="rounded-lg border bg-card p-4 shadow-card">
        <h2 id="cart-heading" className="text-h2 text-primary">{t("checkout.title")}</h2>
        {lines.length === 0 ? (
          <p className="mt-2 text-small text-muted-foreground">{t("checkout.empty")}</p>
        ) : (
          <ul className="mt-2 divide-y">
            {(priced?.lines ?? []).map((l) => (
              <li key={l.barcode} className="flex items-center gap-3 py-2">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-body">{l.name ?? l.barcode}</p>
                  {l.warning === "unknown_barcode" && <p className="text-small text-saakh-warning">{t("checkout.unknown")}</p>}
                  {l.warning === "stock_below_zero" && (
                    <p className="text-small text-saakh-warning">{t("checkout.warningBelowZero", { qty: l.qtyOnHand ?? 0 })}</p>
                  )}
                  {l.warning === "low_stock_after_sale" && (
                    <p className="text-small text-muted-foreground">
                      {t("checkout.warningLowAfter", { qty: Math.max(0, (l.qtyOnHand ?? 0) - l.qty) })}
                    </p>
                  )}
                </div>
                {l.stockItemId && (
                  <Input aria-label={t("checkout.qty")} type="number" inputMode="numeric" min={1} max={500}
                         className="tabular w-16" value={l.qty}
                         onChange={(e) => setQty(l.barcode, Number(e.target.value) || 1)} />
                )}
                <span className="tabular w-20 text-right text-body">{l.lineTotal ? formatINR(l.lineTotal) : "—"}</span>
                <Button type="button" variant="ghost" size="icon" aria-label={t("checkout.remove")} onClick={() => remove(l.barcode)}>
                  <Trash2Icon aria-hidden="true" />
                </Button>
              </li>
            ))}
          </ul>
        )}
        {priced && (
          <p className="mt-2 flex justify-between border-t pt-2 text-h2">
            <span>{t("checkout.total")}</span>
            <span className="tabular">{formatINR(priced.total)}</span>
          </p>
        )}
        {hasUnknown && <p className="mt-2 text-small text-saakh-warning">{t("checkout.removeUnknown")}</p>}
      </section>

      <section className="flex flex-col gap-3 rounded-lg border bg-card p-4 shadow-card">
        <Field>
          <FieldLabel htmlFor="agent-note">{t("checkout.note")}</FieldLabel>
          <div className="flex gap-2">
            <Input id="agent-note" maxLength={200} placeholder={t("checkout.notePlaceholder")} value={note}
                   onChange={(e) => setNote(e.target.value)} />
            <Button type="button" variant="secondary" aria-pressed={listening}
                    onClick={() => (listening ? rec.current?.stop() : listen())}>
              <MicIcon aria-hidden="true" />
              <span className="sr-only">{listening ? t("checkout.listening") : t("checkout.speak")}</span>
            </Button>
          </div>
        </Field>
        <Button type="button" size="lg" disabled={!inSync || hasUnknown || busy} onClick={onAgent}>
          {busy ? t("checkout.working") : t("checkout.agentButton")}
        </Button>
        {agentWarnings.length > 0 && (
          <ul aria-live="polite" className="text-small text-saakh-warning">
            {agentWarnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
        )}

        <Field>
          <FieldLabel htmlFor="pay-mode">{t("checkout.paidBy")}</FieldLabel>
          <select id="pay-mode" className={selectClass} value={mode} onChange={(e) => setMode(e.target.value as PaymentMode)}>
            {MODES.map((m) => <option key={m} value={m}>{t(`checkout.mode.${m}`)}</option>)}
          </select>
        </Field>
        {mode === "khata" && (
          <Field>
            <FieldLabel htmlFor="khata-customer">{t("checkout.customer")}</FieldLabel>
            <select id="khata-customer" className={selectClass} value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
              <option value="">{t("checkout.customerPlaceholder")}</option>
              {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </Field>
        )}
        <Button type="button" variant="secondary" size="lg" onClick={onCheckout}
                disabled={!canCheckout || (mode === "khata" && !customerId)}>
          {t("checkout.checkoutButton")}
        </Button>
      </section>
    </div>
  )
}
