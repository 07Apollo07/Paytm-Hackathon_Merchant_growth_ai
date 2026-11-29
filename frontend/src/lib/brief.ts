import type { Locale } from "@/i18n/config"
import type { TFunction } from "@/i18n/translate"
import type { BriefItem } from "@/types/api"
import { formatINR, formatList, formatWeekday } from "./format"

/**
 * Turns the server's brief items into sentences. Used by the phone (MorningBrief) and the
 * Soundbox emulator so both say exactly the same thing (DESIGN.md §5). Every rupee figure
 * is the server's number through formatINR(); the wording is a fixed template.
 */
export function briefLines(items: BriefItem[], t: TFunction, locale: Locale): string[] {
  return items.map((item) => {
    switch (item.kind) {
      case "sales":
        return t(item.changePct >= 0 ? "brief.salesUp" : "brief.salesDown", {
          amount: formatINR(item.amount),
          pct: Math.abs(item.changePct),
          weekday: formatWeekday(item.weekday, locale),
        })
      case "low_stock":
        return t("brief.lowStock", { item: item.item, qty: item.qty })
      case "khata":
        return t("brief.khata", { count: item.customers, amount: formatINR(item.amount) })
      case "festival":
        return t("brief.festival", { festival: item.festival, days: item.days })
      case "expiry":
        return t("brief.expiry", { items: formatList(item.items, locale), days: item.days, pct: item.discountPct })
      case "tight_week":
        return t("brief.tightWeek")
    }
  })
}
