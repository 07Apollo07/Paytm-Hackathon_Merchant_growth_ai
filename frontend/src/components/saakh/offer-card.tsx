import { TriangleAlertIcon } from "lucide-react"
import { formatINR } from "@/lib/format"
import { getI18n } from "@/i18n/server"
import type { OfferView } from "@/types/api"

/**
 * One loan offer with all seven RBI Digital Lending fields, always, in this order:
 * lender, amount, term, APR, repayment obligation, penal charges, KFS link (DESIGN.md §5).
 * Every card looks the same: no "recommended", no highlight, no animated numbers.
 */
export async function OfferCard({
  offer,
  headingLevel = "h3",
  children,
}: {
  offer: OfferView
  headingLevel?: "h2" | "h3"
  /** The card's single action (See details / Continue with lender). */
  children?: React.ReactNode
}) {
  const { t } = await getI18n()
  const Heading = headingLevel
  const term =
    offer.term.unit === "days" ? t("offers.termDays", { n: offer.term.value }) : t("offers.termMonths", { n: offer.term.value })

  return (
    <article className="rounded-lg border bg-card p-4 shadow-card" aria-labelledby={`offer-${offer.id}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        {/* 1. Lender */}
        <Heading id={`offer-${offer.id}`} className="text-h2 text-primary">
          {offer.lender}
        </Heading>
        {/* 2. Amount */}
        <p className="tabular text-h1 text-primary">{t("offers.upTo", { amount: formatINR(offer.amount) })}</p>
      </div>
      <dl className="tabular mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-body">
        {/* 3. Term */}
        <div>
          <dt className="text-small text-muted-foreground">{t("offers.term")}</dt>
          <dd className="font-medium">{term}</dd>
        </div>
        {/* 4. APR */}
        <div>
          <dt className="text-small text-muted-foreground">{t("offers.apr")}</dt>
          <dd className="font-medium">{t("offers.aprValue", { apr: Number(offer.apr).toFixed(2) })}</dd>
        </div>
        {/* 5. Repayment obligation */}
        <div>
          <dt className="text-small text-muted-foreground">{t("offers.repayment")}</dt>
          <dd className="font-medium">{t(`offers.per.${offer.repayment.per}`, { amount: formatINR(offer.repayment.amount) })}</dd>
        </div>
        {/* 6. Penal charges (lender's wording) */}
        <div>
          <dt className="text-small text-muted-foreground">{t("offers.penal")}</dt>
          <dd className="font-medium">{offer.penalCharges}</dd>
        </div>
      </dl>

      {offer.borrowingCheck?.flag && <BorrowingCheck pct={offer.borrowingCheck.sharePctOfDailyIncome} />}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        {/* 7. Key Fact Statement */}
        <a
          href={offer.kfsUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-11 items-center font-semibold text-saakh-link underline-offset-4 hover:underline"
        >
          {t("offers.kfs")}
          <span className="sr-only"> {t("common.newTab")}</span>
        </a>
        {children}
      </div>
    </article>
  )
}

/** Warns when a repayment would take too much of daily income. Shown on the offer card. */
async function BorrowingCheck({ pct }: { pct: number }) {
  const { t } = await getI18n()
  return (
    <div className="mt-3 flex gap-2 rounded-lg border border-saakh-warning/30 bg-saakh-warning/8 p-3">
      <TriangleAlertIcon aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-saakh-warning" />
      <p className="text-small">
        <strong className="text-saakh-warning">{t("borrowing.title")}.</strong> {t("borrowing.body", { pct })}
      </p>
    </div>
  )
}
