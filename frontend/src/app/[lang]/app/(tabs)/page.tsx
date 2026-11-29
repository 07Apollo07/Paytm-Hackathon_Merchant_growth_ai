import type { Metadata } from "next"
import Link from "next/link"
import { Suspense } from "react"
import { CalendarClockIcon, ScanBarcodeIcon, NotebookPenIcon, PackageCheckIcon, ReceiptTextIcon } from "lucide-react"
import { ShopHeader, ShopHeaderSkeleton } from "@/components/layout/shop-header"
import { FakePaymentAlert } from "@/components/saakh/fake-payment-alert"
import { LoanModuleCard } from "@/components/saakh/loan-module-card"
import { MorningBrief } from "@/components/saakh/morning-brief"
import { TopCard } from "@/components/saakh/top-card"
import { ErrorState } from "@/components/saakh/error-state"
import { buttonVariants } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { getHome } from "@/lib/api/queries"
import { formatINR } from "@/lib/format"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("home.title") }
}

/**
 * Home (DESIGN.md §11): greeting + shop → fake payment alert → morning brief →
 * today's cards → loan module card.
 */
export default function HomePage() {
  return (
    <Suspense fallback={<HomeSkeleton />}>
      <Home />
    </Suspense>
  )
}

async function Home() {
  const [res, { t, locale }] = await Promise.all([getHome(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const { data: home, source } = res
  const { cards } = home
  const app = `/${locale}/app`

  return (
    <>
      <ShopHeader shop={home.shop} />
      <div className="flex flex-col gap-3 px-4 pt-4">
        {home.fakePaymentAlerts.map((alert) => (
          <FakePaymentAlert key={alert.id} alert={alert} />
        ))}

        <MorningBrief items={home.brief} source={source} />

        <Link href={`${app}/checkout`} className={buttonVariants({ size: "lg", className: "w-full" })}>
          <ScanBarcodeIcon aria-hidden="true" />
          {t("stock.checkout")}
        </Link>

        <section aria-labelledby="today-heading">
          <h2 id="today-heading" className="sr-only">
            {t("home.todayCards")}
          </h2>
          <div className="grid grid-cols-2 gap-3">
            {cards.billToReview && (
              <TopCard
                index={0}
                href={`${app}/bills/${cards.billToReview.billId}`}
                tone="warning"
                icon={ReceiptTextIcon}
                label={t("home.billLabel")}
                title={cards.billToReview.distributor}
                detail={
                  cards.billToReview.flag === "price_rise"
                    ? t("home.billPriceRise")
                    : cards.billToReview.flag === "missed_scheme"
                      ? t("home.billMissedScheme")
                      : t("home.billNoFlag")
                }
              />
            )}
            <TopCard
              index={1}
              href={`${app}/khata`}
              icon={NotebookPenIcon}
              label={t("home.khataLabel")}
              title={t("home.khataOwed", { amount: formatINR(cards.khata.totalOwed) })}
              detail={t("home.khataCustomers", { count: cards.khata.customers })}
            />
            {cards.reorder && (
              <TopCard
                index={2}
                href={`${app}/reorder`}
                icon={PackageCheckIcon}
                label={
                  cards.reorder.festival
                    ? t("home.reorderLabel", { festival: cards.reorder.festival })
                    : t("home.reorderLabelGeneric")
                }
                title={t("home.reorderTitle")}
                detail={t("home.reorderFor", { distributor: cards.reorder.distributor })}
              />
            )}
            <TopCard
              index={3}
              href={`${app}/money`}
              icon={CalendarClockIcon}
              tone={cards.forecast.tightWeek ? "warning" : "info"}
              label={t("home.forecastLabel")}
              title={cards.forecast.tightWeek ? t("home.tightTitle") : t("home.okTitle")}
              detail={
                cards.forecast.reason === "rent_and_bill"
                  ? t("home.reasonRentBill")
                  : cards.forecast.reason === "bill"
                    ? t("home.reasonBill")
                    : cards.forecast.reason === "rent"
                      ? t("home.reasonRent")
                      : ""
              }
            />
          </div>
        </section>

        <LoanModuleCard eligibility={home.loan} />
      </div>
    </>
  )
}

function HomeSkeleton() {
  return (
    <div aria-busy="true">
      <ShopHeaderSkeleton />
      <div className="flex flex-col gap-3 px-4 pt-4">
        <Skeleton className="h-44 rounded-lg" />
        <div className="grid grid-cols-2 gap-3">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-32 rounded-lg" />
          ))}
        </div>
        <Skeleton className="h-20 rounded-lg" />
      </div>
    </div>
  )
}
