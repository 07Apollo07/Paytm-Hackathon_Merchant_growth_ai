import type { Metadata } from "next"
import { Suspense } from "react"
import { PageHeader } from "@/components/layout/page-header"
import { DemoChip } from "@/components/saakh/demo-chip"
import { ErrorState } from "@/components/saakh/error-state"
import { SoundboxDisplay } from "@/components/saakh/soundbox-display"
import { Skeleton } from "@/components/ui/skeleton"
import { getSoundbox } from "@/lib/api/queries"
import { briefLines } from "@/lib/brief"
import { formatINR, formatTime } from "@/lib/format"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("soundbox.title") }
}

/** Soundbox emulator for the demo (DESIGN.md §11): display, transcript, event log. */
export default async function SoundboxPage() {
  const { t } = await getI18n()
  return (
    <div className="mx-auto min-h-dvh max-w-120">
      <PageHeader title={t("soundbox.title")} backHref="/app" />
      <main className="px-4 py-4">
        <Suspense fallback={<Skeleton aria-busy="true" className="h-96 rounded-lg" />}>
          <Soundbox />
        </Suspense>
      </main>
    </div>
  )
}

async function Soundbox() {
  const [res, { t, locale }] = await Promise.all([getSoundbox(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const { data, source } = res
  const events = data.events.map((e) => ({
    ...e,
    time: formatTime(e.at, locale),
    text:
      e.type === "fake_payment"
        ? t("soundbox.fake", { amount: formatINR(e.amount ?? 0) })
        : t("soundbox.paid", { amount: formatINR(e.amount ?? 0) }),
  }))
  return (
    <>
      <p className="mb-3 flex items-center gap-2 text-small text-muted-foreground">
        {data.shop.shopName} <DemoChip source={source} />
      </p>
      <SoundboxDisplay events={events} briefLines={briefLines(data.brief, t, locale)} />
    </>
  )
}
