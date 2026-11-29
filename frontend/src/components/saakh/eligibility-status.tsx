import { Progress } from "@/components/ui/progress"
import { formatDate, formatINR } from "@/lib/format"
import { getI18n } from "@/i18n/server"
import type { EligibilityView } from "@/types/api"

/**
 * "Eligible for up to ₹X" or "Not eligible yet" with the reason (DESIGN.md §5).
 * Never the word "rejected". The amount is static here (offer screens never animate money).
 */
export async function EligibilityStatus({ eligibility }: { eligibility: EligibilityView }) {
  const { t, locale } = await getI18n()

  if (eligibility.status === "eligible") {
    return (
      <div className="rounded-lg border border-saakh-cyan/40 bg-secondary p-4">
        <p className="text-body">{t("money.eligibility.upTo")}</p>
        <p className="tabular text-display text-primary">{formatINR(eligibility.upTo)}</p>
        <p className="mt-1 text-small text-muted-foreground">
          {t("money.eligibility.checked", { lenders: eligibility.lendersChecked, offers: eligibility.offersMatched })}
        </p>
      </div>
    )
  }

  const { reason } = eligibility
  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <p className="text-h2 font-semibold text-primary">{t("notEligible.title")}</p>
      <p>
        {reason.kind === "history_months"
          ? t("notEligible.history", { have: reason.have, need: reason.need })
          : t("notEligible.lowDigital")}
      </p>
      {reason.kind === "history_months" && (
        <div>
          <p className="text-small text-muted-foreground" id="history-progress">
            {t("notEligible.progress", { have: reason.have, need: reason.need })}
          </p>
          <Progress
            className="mt-1"
            value={Math.round((reason.have / reason.need) * 100)}
            aria-labelledby="history-progress"
          />
        </div>
      )}
      <p>{t("notEligible.whatToDo")}</p>
      {eligibility.checkAgainOn && (
        <p className="text-small text-muted-foreground">
          {t("notEligible.checkAgain", { date: formatDate(eligibility.checkAgainOn, locale) })}
        </p>
      )}
    </div>
  )
}
