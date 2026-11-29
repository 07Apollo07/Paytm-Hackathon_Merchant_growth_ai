import type { Metadata } from "next"
import Link from "next/link"
import { notFound } from "next/navigation"
import { Suspense } from "react"
import { CircleCheckIcon } from "lucide-react"
import { PageHeader } from "@/components/layout/page-header"
import { BillReview } from "@/components/saakh/bill-review"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { getBill } from "@/lib/api/queries"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("bill.title") }
}

/** Bill review (DESIGN.md §11): BillReview → changed stock rows. Primary action: Confirm. */
export default async function BillPage({ params }: PageProps<"/[lang]/app/bills/[billId]">) {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("bill.title")} backHref="/app" />
      <Suspense fallback={<BillSkeleton />}>
        <Bill params={params} />
      </Suspense>
    </>
  )
}

async function Bill({ params }: { params: PageProps<"/[lang]/app/bills/[billId]">["params"] }) {
  const { billId } = await params
  const [res, { t, locale }] = await Promise.all([getBill(billId), getI18n()])
  if (!res) notFound()

  if (res.data.reviewed) {
    // After "Confirm": point to the stock list, where the changed rows are highlighted.
    return (
      <div className="mx-4 mt-6 flex flex-col items-start gap-3 rounded-lg border bg-card p-4 shadow-card" role="status">
        <CircleCheckIcon aria-hidden="true" className="size-6 text-saakh-success" />
        <p>{t("bill.alreadyReviewed")}</p>
        <Button asChild size="lg">
          <Link href={`/${locale}/app/stock`}>{t("bill.seeStock")}</Link>
        </Button>
      </div>
    )
  }
  return <BillReview bill={res.data} source={res.source} />
}

function BillSkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-3 px-4 pt-4">
      <Skeleton className="h-32 rounded-lg" />
      <Skeleton className="h-16 rounded-lg" />
      <Skeleton className="h-72 rounded-lg" />
    </div>
  )
}
