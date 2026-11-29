import type { Metadata } from "next"
import Link from "next/link"
import { Suspense } from "react"
import { BarcodeIcon, ChevronRightIcon, ScanBarcodeIcon } from "lucide-react"
import { PageHeader } from "@/components/layout/page-header"
import { DemoChip } from "@/components/saakh/demo-chip"
import { ErrorState } from "@/components/saakh/error-state"
import { ExpiringItems } from "@/components/saakh/expiring-items"
import { StockInButtons } from "@/components/saakh/stock-in-buttons"
import { StockList } from "@/components/saakh/stock-list"
import { buttonVariants } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { getStock } from "@/lib/api/queries"
import { formatDate } from "@/lib/format"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("stock.title") }
}

/** Stock (DESIGN.md §11): StockList, low stock first → "Add a bill". */
export default async function StockPage() {
  const { t, locale } = await getI18n()
  return (
    <>
      <PageHeader title={t("stock.title")} />
      <div className="flex flex-col gap-3 px-4 pt-4">
        <div className="grid grid-cols-2 gap-2">
          <Link href={`/${locale}/app/checkout`} className={buttonVariants({ size: "lg", className: "w-full" })}>
            <ScanBarcodeIcon aria-hidden="true" />
            {t("stock.checkout")}
          </Link>
          <Link href={`/${locale}/app/barcodes`} className={buttonVariants({ variant: "secondary", size: "lg", className: "w-full" })}>
            <BarcodeIcon aria-hidden="true" />
            {t("stock.barcodes")}
          </Link>
        </div>
        <StockInButtons />
        <Suspense fallback={<StockSkeleton />}>
          <Stock />
        </Suspense>
      </div>
    </>
  )
}

async function Stock() {
  const [res, { t, locale }] = await Promise.all([getStock(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const { data, source } = res
  return (
    <>
      {data.billsToReview.length > 0 && (
        <section aria-labelledby="bills-heading" className="rounded-lg border bg-card p-4 shadow-card">
          <h2 id="bills-heading" className="flex items-center gap-2 text-h2 text-primary">
            {t("stock.billsWaiting")} <DemoChip source={source} />
          </h2>
          <ul className="mt-1">
            {data.billsToReview.map((bill) => (
              <li key={bill.billId}>
                <Link
                  href={`/${locale}/app/bills/${bill.billId}`}
                  className="flex min-h-12 items-center justify-between gap-3 rounded-lg py-2 hover:bg-muted"
                >
                  <span>
                    {t("stock.billFrom", { distributor: bill.distributor, date: formatDate(bill.billDate, locale) })}
                  </span>
                  <span className="inline-flex items-center gap-1 font-semibold text-saakh-link">
                    {t("stock.review")} <ChevronRightIcon aria-hidden="true" className="size-4" />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      <ExpiringItems items={data.expiring} />
      <StockList items={data.items} />
    </>
  )
}

function StockSkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-3">
      <Skeleton className="h-24 rounded-lg" />
      <Skeleton className="h-96 rounded-lg" />
    </div>
  )
}
