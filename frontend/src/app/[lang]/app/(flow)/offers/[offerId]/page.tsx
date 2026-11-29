import type { Metadata } from "next"
import { notFound } from "next/navigation"
import { Suspense } from "react"
import { PageHeader } from "@/components/layout/page-header"
import { StickyActionBar, StickyActionSpacer } from "@/components/layout/sticky-action-bar"
import { HandoffDialog } from "@/components/saakh/handoff-dialog"
import { OfferCard } from "@/components/saakh/offer-card"
import { Skeleton } from "@/components/ui/skeleton"
import { getOffers } from "@/lib/api/queries"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("offers.detailTitle") }
}

/** Offer detail (DESIGN.md §11): OfferCard in full + KFS link → sticky "Continue with [lender]". */
export default async function OfferDetailPage({ params }: PageProps<"/[lang]/app/offers/[offerId]">) {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("offers.detailTitle")} backHref="/app/offers" />
      <Suspense fallback={<Skeleton aria-busy="true" className="mx-4 mt-4 h-64 rounded-lg" />}>
        <OfferDetail params={params} />
      </Suspense>
    </>
  )
}

async function OfferDetail({ params }: { params: PageProps<"/[lang]/app/offers/[offerId]">["params"] }) {
  const { offerId } = await params
  const [res, { t }] = await Promise.all([getOffers(), getI18n()])
  const offer = res?.data.offers.find((o) => o.id === offerId)
  if (!offer) notFound()

  return (
    <>
      <div className="flex flex-col gap-3 px-4 pt-4">
        <OfferCard offer={offer} headingLevel="h2" />
        <p className="text-small text-muted-foreground">{t("offers.footer")}</p>
        <StickyActionSpacer />
      </div>
      <StickyActionBar>
        <HandoffDialog offerId={offer.id} lender={offer.lender} handoffUrl={offer.handoffUrl} />
      </StickyActionBar>
    </>
  )
}
