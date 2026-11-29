import type { Metadata } from "next"
import { Suspense } from "react"
import { PageHeader } from "@/components/layout/page-header"
import { CheckoutCart } from "@/components/saakh/checkout/checkout-cart"
import { ErrorState } from "@/components/saakh/error-state"
import { Skeleton } from "@/components/ui/skeleton"
import { getCustomers, getStock } from "@/lib/api/queries"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("checkout.title") }
}

/** Checkout (barcode cart): scan → cart priced by the API → Checkout or Let Saakh check out. */
export default async function CheckoutPage() {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("checkout.title")} backHref="/app/stock" />
      <div className="px-4 pt-4 pb-8">
        <Suspense fallback={<Skeleton className="h-96 w-full rounded-lg" />}>
          <Checkout />
        </Suspense>
      </div>
    </>
  )
}

async function Checkout() {
  const [stock, customers, { t }] = await Promise.all([getStock(), getCustomers(), getI18n()])
  if (!stock || !customers) return <ErrorState message={t("errors.generic")} />
  const items = stock.data.items.flatMap((i) => (i.barcode ? [{ id: i.id, name: i.name, barcode: i.barcode }] : []))
  return <CheckoutCart items={items} customers={customers.data} />
}
