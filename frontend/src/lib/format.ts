import { intlLocale, type Locale } from "@/i18n/config"
import type { Numeric } from "@/types/schema"

/**
 * The one rupee formatter (DESIGN.md §3): en-IN grouping, INR, 0 decimals → ₹1,20,000.
 * Display only. Never use the result, or the input, for arithmetic.
 */
const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
})

export function formatINR(value: Numeric): string {
  const n = typeof value === "number" ? value : Number(value)
  return Number.isFinite(n) ? inr.format(n) : "₹—"
}

/** Plain numbers (counts, percentages) with Western digits in every language. */
export function formatNumber(value: number, locale: Locale, options?: Intl.NumberFormatOptions) {
  return new Intl.NumberFormat(intlLocale(locale), options).format(value)
}

/** Shop-local dates and times. All demo shops are in India. */
const TZ = "Asia/Kolkata"

export function formatDate(iso: string, locale: Locale, options: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" }) {
  // Date-only strings (YYYY-MM-DD) are calendar dates, not instants: format them in UTC.
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(iso)
  return new Intl.DateTimeFormat(intlLocale(locale), { ...options, timeZone: dateOnly ? "UTC" : TZ }).format(
    new Date(iso)
  )
}

export function formatTime(iso: string, locale: Locale) {
  return new Intl.DateTimeFormat(intlLocale(locale), { hour: "numeric", minute: "2-digit", timeZone: TZ }).format(
    new Date(iso)
  )
}

/** Weekday name for 0 = Sunday … 6 = Saturday. 4 Jan 1970 was a Sunday. */
export function formatWeekday(weekday: number, locale: Locale) {
  return new Intl.DateTimeFormat(intlLocale(locale), { weekday: "long", timeZone: "UTC" }).format(
    new Date(Date.UTC(1970, 0, 4 + weekday))
  )
}

/** A list like "Bread and curd" in the merchant's language. */
export function formatList(items: string[], locale: Locale) {
  return new Intl.ListFormat(intlLocale(locale), { style: "long", type: "conjunction" }).format(items)
}
