import type { Metadata } from "next"
import { Suspense } from "react"
import { BadgeCheckIcon, CircleCheckIcon } from "lucide-react"
import { PageHeader } from "@/components/layout/page-header"
import { StickyActionBar, StickyActionSpacer } from "@/components/layout/sticky-action-bar"
import { ActionButton } from "@/components/saakh/action-button"
import { DemoChip } from "@/components/saakh/demo-chip"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { sendReorderDraft } from "@/lib/actions"
import { getReorder } from "@/lib/api/queries"
import { formatINR } from "@/lib/format"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("reorder.linesTitle") }
}

/** Reorder (DESIGN.md §11): ReorderDraft for the next festival → distributor. Send to distributor. */
export default function ReorderPage() {
  return (
    <Suspense fallback={<ReorderSkeleton />}>
      <Reorder />
    </Suspense>
  )
}

async function Reorder() {
  const [res, { t }] = await Promise.all([getReorder(), getI18n()])
  // 404: no distributor order is due for this shop right now.
  if (!res)
    return (
      <>
        <PageHeader title={t("reorder.titleGeneric")} backHref="/app" />
        <p className="mx-4 mt-6 rounded-lg border bg-card p-4 shadow-card">{t("reorder.none")}</p>
      </>
    )
  const { data: draft, source } = res
  const sent = draft.status === "sent"

  return (
    <>
      <PageHeader
        title={draft.festival ? t("reorder.title", { festival: draft.festival }) : t("reorder.titleGeneric")}
        backHref="/app"
      />
      <div className="flex flex-col gap-3 px-4 pt-4">
        <p className="text-body">
          {draft.festival && draft.daysToFestival !== null
            ? t("reorder.intro", { festival: draft.festival, days: draft.daysToFestival })
            : t("reorder.introGeneric")}
        </p>

        <Card>
          <CardHeader>
            <p className="text-small text-muted-foreground">{t("reorder.distributor")}</p>
            <CardTitle className="flex items-center gap-2">
              {draft.distributor.name} <DemoChip source={source} />
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-2 text-small text-muted-foreground">
            <span className="break-all">{draft.distributor.vpa}</span>
            {draft.distributor.vpaValid && (
              <Badge variant="success">
                <BadgeCheckIcon aria-hidden="true" />
                {t("reorder.vpaOk")}
              </Badge>
            )}
          </CardContent>
        </Card>

        <section aria-labelledby="reorder-lines" className="rounded-lg border bg-card shadow-card">
          <h2 id="reorder-lines" className="px-4 pt-4 pb-1 text-h2 text-primary">
            {t("reorder.linesTitle")}
          </h2>
          <ul className="divide-y">
            {draft.lines.map((line) => (
              <li key={line.stockItemId} className="flex items-center justify-between gap-3 px-4 py-3">
                <div>
                  <p className="text-primary">{line.name}</p>
                  <p className="tabular text-small text-muted-foreground">
                    {t("reorder.packs", { packs: line.packs, size: line.packSize })}
                  </p>
                </div>
                <span className="tabular text-primary">{formatINR(line.estCost)}</span>
              </li>
            ))}
          </ul>
          <div className="flex items-center justify-between gap-3 border-t px-4 py-3">
            <span className="font-semibold text-primary">
              {t("reorder.total")} <span className="text-small font-normal text-saakh-warning">· {t("common.estimate")}</span>
            </span>
            <span className="tabular text-h2 font-bold text-primary">{formatINR(draft.estimatedTotal)}</span>
          </div>
          <p className="px-4 pb-4 text-small text-muted-foreground">{t("reorder.totalNote")}</p>
        </section>

        {sent && (
          <p role="status" className="flex items-center gap-2 rounded-lg bg-saakh-success/10 p-4 text-saakh-success">
            <CircleCheckIcon aria-hidden="true" className="size-5" />
            {t("reorder.alreadySent", { distributor: draft.distributor.name })}
          </p>
        )}
        <StickyActionSpacer />
      </div>

      {!sent && (
        <StickyActionBar>
          <ActionButton
            size="lg"
            className="w-full"
            action={sendReorderDraft.bind(null, draft.draftId)}
            successMessage={t("reorder.sent", { distributor: draft.distributor.name })}
          >
            {t("reorder.send")}
          </ActionButton>
        </StickyActionBar>
      )}
    </>
  )
}

function ReorderSkeleton() {
  return (
    <div aria-busy="true">
      <div className="h-14 border-b bg-card" />
      <div className="flex flex-col gap-3 px-4 pt-4">
        <Skeleton className="h-6 w-3/4" />
        <Skeleton className="h-24 rounded-lg" />
        <Skeleton className="h-72 rounded-lg" />
      </div>
    </div>
  )
}
