import { TriangleAlertIcon } from "lucide-react"
import { ActionButton } from "@/components/saakh/action-button"
import { acknowledgeFakePayment } from "@/lib/actions"
import { formatINR, formatTime } from "@/lib/format"
import { getI18n } from "@/i18n/server"
import type { FakePaymentAlertView } from "@/types/api"

/**
 * "No payment received for ₹X" (DESIGN.md §5). Danger colour + icon + words, announced
 * assertively. Never dismissed automatically: only the merchant's tap clears it.
 */
export async function FakePaymentAlert({ alert }: { alert: FakePaymentAlertView }) {
  const { t, locale } = await getI18n()
  return (
    <div
      role="alert"
      aria-live="assertive"
      className="rounded-lg border border-saakh-danger/30 bg-saakh-danger/8 p-4"
    >
      <div className="flex gap-3">
        <TriangleAlertIcon aria-hidden="true" className="mt-0.5 size-6 shrink-0 text-saakh-danger" />
        <div className="min-w-0">
          <p className="text-h2 font-bold text-saakh-danger">
            {t("fakePayment.title", { amount: formatINR(alert.amount) })}
          </p>
          <p className="mt-1 text-body text-foreground">
            {t("fakePayment.body", { time: formatTime(alert.alertTime, locale) })}
          </p>
          <ActionButton
            variant="outline"
            className="mt-3 border-saakh-danger/40 text-saakh-danger"
            action={acknowledgeFakePayment.bind(null, alert.id)}
          >
            {t("fakePayment.ack")}
          </ActionButton>
        </div>
      </div>
    </div>
  )
}
