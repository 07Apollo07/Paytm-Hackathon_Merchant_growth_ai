import type { Metadata } from "next"
import Link from "next/link"
import { Suspense } from "react"
import { PageHeader } from "@/components/layout/page-header"
import { DemoChip } from "@/components/saakh/demo-chip"
import { EligibilityStatus } from "@/components/saakh/eligibility-status"
import { ErrorState } from "@/components/saakh/error-state"
import { GrowNudge } from "@/components/saakh/money-cards"
import { OfferCard } from "@/components/saakh/offer-card"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { getOffers } from "@/lib/api/queries"
import { formatINR } from "@/lib/format"
import { getI18n } from "@/i18n/server"
import type { UnmatchedLenderView } from "@/types/api"
import type { TFunction } from "@/i18n/translate"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("offers.title") }
}

/**
 * Offers (DESIGN.md §11): EligibilityStatus → OfferComparison (matching offers, then lenders
 * that didn't match) → GrowNudge. Neutral by design (RBI Digital Lending Directions).
 */
export default async function OffersPage() {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("offers.title")} backHref="/app/money" />
      <Suspense fallback={<OffersSkeleton />}>
        <Offers />
      </Suspense>
    </>
  )
}

function unmatchedText(u: UnmatchedLenderView, t: TFunction) {
  switch (u.reason.kind) {
    case "months_on_paytm":
      return t("offers.reason.months_on_paytm", { lender: u.lender, need: u.reason.need, have: u.reason.have })
    case "min_daily_sales":
      return t("offers.reason.min_daily_sales", { lender: u.lender, amount: formatINR(u.reason.need) })
    case "category_not_served":
      return t("offers.reason.category_not_served", { lender: u.lender })
  }
}

async function Offers() {
  const [res, { t, locale }] = await Promise.all([getOffers(), getI18n()])
  if (!res) return <ErrorState message={t("errors.offers")} />
  const { data, source } = res

  return (
    <div className="flex flex-col gap-3 px-4 pt-4 pb-6">
      <EligibilityStatus eligibility={data.eligibility} />

      {data.offers.length > 0 ? (
        <section aria-labelledby="offers-heading" className="flex flex-col gap-3">
          <div>
            <h2 id="offers-heading" className="flex items-center gap-2 text-h2 text-primary">
              {t("offers.listTitle")} <DemoChip source={source} />
            </h2>
            <p className="text-small text-muted-foreground">{t("offers.sorted")}</p>
          </div>
          {/* Server order (lowest APR first). Never re-sort, badge or highlight here. */}
          {data.offers.map((offer) => (
            <OfferCard key={offer.id} offer={offer}>
              <Button asChild variant="outline">
                <Link href={`/${locale}/app/offers/${offer.id}`}>
                  {t("offers.details")}
                  <span className="sr-only">: {offer.lender}</span>
                </Link>
              </Button>
            </OfferCard>
          ))}
        </section>
      ) : (
        <p className="rounded-lg border bg-card p-4">{t("offers.none")}</p>
      )}

      {data.unmatched.length > 0 && (
        <section aria-labelledby="unmatched-heading" className="rounded-lg border bg-card p-4">
          <h2 id="unmatched-heading" className="text-small font-semibold text-muted-foreground">
            {t("offers.didntMatch")}
          </h2>
          <ul className="mt-1 flex flex-col gap-1">
            {data.unmatched.map((u) => (
              <li key={u.lender}>{unmatchedText(u, t)}</li>
            ))}
          </ul>
        </section>
      )}

      {data.nudge && <GrowNudge nudge={data.nudge} />}

      <p className="border-t pt-4 text-small text-muted-foreground">{t("offers.footer")}</p>
    </div>
  )
}

function OffersSkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-3 px-4 pt-4">
      <Skeleton className="h-32 rounded-lg" />
      <Skeleton className="h-52 rounded-lg" />
      <Skeleton className="h-52 rounded-lg" />
    </div>
  )
}
