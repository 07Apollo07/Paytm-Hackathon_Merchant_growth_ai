import { ActionButton } from "@/components/saakh/action-button"
import { sendKhataReminder } from "@/lib/actions"
import { formatINR } from "@/lib/format"
import { getI18n } from "@/i18n/server"
import type { KhataView } from "@/types/api"

/**
 * Preview of the WhatsApp reminder with a Paytm payment link (DESIGN.md §5).
 * Sent only after "Send reminder"; the API enforces one a week and opted-in customers only.
 */
export async function KhataReminder({ draft }: { draft: NonNullable<KhataView["reminderDraft"]> }) {
  const { t } = await getI18n()
  return (
    <section aria-labelledby="khata-reminder" className="rounded-lg border bg-card p-4 shadow-card">
      <h2 id="khata-reminder" className="text-h2 text-primary">
        {t("khata.reminderTitle", { name: draft.customerName })}
      </h2>
      <blockquote className="mt-3 rounded-lg bg-saakh-success/10 p-3 text-body text-foreground">
        {t("khata.reminderBody", {
          name: draft.customerName,
          amount: formatINR(draft.amount),
          shop: draft.shopName,
        })}{" "}
        <a
          href={draft.paymentLinkUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="font-semibold text-saakh-link underline underline-offset-2"
        >
          {t("khata.paymentLink")}
          <span className="sr-only"> {t("common.newTab")}</span>
        </a>
      </blockquote>
      <p className="mt-2 text-small text-muted-foreground">{t("khata.weeklyLimit")}</p>
      <ActionButton
        size="lg"
        className="mt-3 w-full"
        action={sendKhataReminder.bind(null, draft.entryId)}
        successMessage={t("khata.sent", { name: draft.customerName })}
      >
        {t("khata.send")}
      </ActionButton>
    </section>
  )
}
