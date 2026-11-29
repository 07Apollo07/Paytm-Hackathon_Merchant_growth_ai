import Link from "next/link"
import { ChevronRightIcon } from "lucide-react"
import { SaakhArc } from "@/components/saakh/saakh-arc"
import { formatINR } from "@/lib/format"
import { getI18n } from "@/i18n/server"
import type { EligibilityView } from "@/types/api"

/**
 * Home's loan entry point: "Eligible for up to ₹X · N offers" (DESIGN.md §11), with a small
 * Saakh arc showing how far today's limit is towards the next level.
 */
export async function LoanModuleCard({ eligibility }: { eligibility: EligibilityView }) {
  const { t, locale } = await getI18n()
  const eligible = eligibility.status === "eligible"
  const text = eligible
    ? t("home.loanEligible", { amount: formatINR(eligibility.upTo), count: eligibility.offersMatched })
    : t("home.loanNotYet")
  return (
    <Link
      href={`/${locale}/app/offers`}
      className="flex min-h-20 animate-arrive items-center gap-3 rounded-lg bg-primary px-4 py-4 text-primary-foreground shadow-card hover:bg-primary/95"
      style={{ "--arrive-index": 4 } as React.CSSProperties}
    >
      <SaakhArc pct={eligible ? eligibility.meterPct : 15} className="w-12 shrink-0" strokeWidth={12} />
      <span className="min-w-0 flex-1">
        <span className="block text-small text-white/85">{t("home.loanLabel")}</span>
        <span className="mt-0.5 block text-h2 font-bold">{text}</span>
      </span>
      <ChevronRightIcon aria-hidden="true" className="size-6 shrink-0" />
    </Link>
  )
}
