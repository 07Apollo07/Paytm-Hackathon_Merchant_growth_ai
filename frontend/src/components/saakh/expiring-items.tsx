import { Badge } from "@/components/ui/badge"
import { ActionButton } from "@/components/saakh/action-button"
import { sendExpiryOffer } from "@/lib/actions"
import { getI18n } from "@/i18n/server"
import type { ExpiringItemView } from "@/types/api"

/**
 * Phase 2 demo item: items expiring within 7 days, a suggested discount, and a WhatsApp
 * offer to opted-in repeat customers that goes out only after the merchant taps.
 */
export async function ExpiringItems({ items }: { items: ExpiringItemView[] }) {
  const { t } = await getI18n()
  if (items.length === 0) return null
  return (
    <section aria-labelledby="expiring-heading" className="rounded-lg border bg-card p-4 shadow-card">
      <h2 id="expiring-heading" className="text-h2 text-primary">
        {t("stock.expiringTitle")}
      </h2>
      <ul className="mt-2 flex flex-col divide-y">
        {items.map((item) => (
          <li key={item.stockItemId} className="flex flex-col gap-2 py-3">
            <div className="flex items-center justify-between gap-3">
              <p className="font-medium text-primary">{item.name}</p>
              <Badge variant="warning">
                {item.expiresInDays <= 0 ? t("stock.expiresToday") : t("stock.expiresIn", { days: item.expiresInDays })}
              </Badge>
            </div>
            <p className="text-body">
              {t("stock.expiryDiscount", { pct: item.suggestedDiscountPct })}
              <span className="ml-1 text-small text-muted-foreground">· {t("common.estimate")}</span>
            </p>
            <p className="text-small text-muted-foreground">
              {t("stock.expiryTellHint", { count: item.repeatCustomersOptedIn })}
            </p>
            <ActionButton
              variant="secondary"
              className="self-start"
              action={sendExpiryOffer.bind(null, item.stockItemId)}
              successMessage={t("stock.expirySent")}
            >
              {t("stock.expiryTell")}
            </ActionButton>
          </li>
        ))}
      </ul>
    </section>
  )
}
