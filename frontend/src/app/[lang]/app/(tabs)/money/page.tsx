import type { Metadata } from "next"
import Link from "next/link"
import { Suspense } from "react"
import { PageHeader } from "@/components/layout/page-header"
import { ConsentSheet } from "@/components/saakh/consent-sheet"
import { DemoChip } from "@/components/saakh/demo-chip"
import { EligibilityStatus } from "@/components/saakh/eligibility-status"
import { ErrorState } from "@/components/saakh/error-state"
import { CashFlowCard, CreditHealthCard, GrowNudge, LimitReasons } from "@/components/saakh/money-cards"
import { PnlCard } from "@/components/saakh/pnl-card"
import { SaakhMeter } from "@/components/saakh/saakh-meter"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { getMoney } from "@/lib/api/queries"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("money.title") }
}

/**
 * Money (DESIGN.md §11): CashFlowCard → SaakhMeter → LimitReasons → GrowNudge →
 * CreditHealthCard. Primary action: See offers. P&L sits after cash flow (Phase 3).
 */
export default async function MoneyPage() {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("money.title")} />
      <Suspense fallback={<MoneySkeleton />}>
        <Money />
      </Suspense>
    </>
  )
}

async function Money() {
  const [res, { t, locale }] = await Promise.all([getMoney(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const { data: money, source } = res
  const e = money.eligibility

  return (
    <div className="flex flex-col gap-3 px-4 pt-4">
      <CashFlowCard days={money.cashFlow} source={source} />
      <PnlCard pnl={money.pnl} />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            {t("money.eligibility.title")} <DemoChip source={source} />
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          {e.status === "eligible" ? (
            <>
              <SaakhMeter upTo={e.upTo} upToValue={Number(e.upTo)} nextLevel={e.nextLevel} meterPct={e.meterPct} />
              <p className="text-center text-small text-muted-foreground">
                {t("money.eligibility.checked", { lenders: e.lendersChecked, offers: e.offersMatched })}
              </p>
            </>
          ) : (
            <EligibilityStatus eligibility={e} />
          )}
          <Button asChild size="lg">
            <Link href={`/${locale}/app/offers`}>{t("money.seeOffers")}</Link>
          </Button>
        </CardContent>
      </Card>

      <LimitReasons reasons={money.reasons} />
      {money.nudge && <GrowNudge nudge={money.nudge} />}
      <CreditHealthCard health={money.creditHealth} />
      <ConsentSheet />
    </div>
  )
}

function MoneySkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-3 px-4 pt-4">
      <Skeleton className="h-80 rounded-lg" />
      <Skeleton className="h-72 rounded-lg" />
      <Skeleton className="h-80 rounded-lg" />
    </div>
  )
}
