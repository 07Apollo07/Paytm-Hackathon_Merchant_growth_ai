import type { Metadata } from "next"
import { Suspense } from "react"
import { CaseButton } from "@/components/console/case-button"
import { ExportButton } from "@/components/console/export-button"
import { KpiNumber } from "@/components/console/kpi-number"
import { ErrorState } from "@/components/saakh/error-state"
import { Badge } from "@/components/ui/badge"
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { getConsole } from "@/lib/api/queries"
import { formatINR, formatTime } from "@/lib/format"
import { cn } from "@/lib/utils"
import { getI18n } from "@/i18n/server"
import type { Locale } from "@/i18n/config"
import type { TFunction } from "@/i18n/translate"
import type { ConsoleCaseView } from "@/types/api"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("console.title") }
}

/**
 * Paytm ops console (DESIGN.md §11): KPI row → by-segment table → needs-a-person list →
 * AI safety panel. Fluid up to 1280px; the side panel stacks under the table on phones.
 */
/** The server sends case values; the wording is ours. */
function caseText(c: ConsoleCaseView, t: TFunction, locale: Locale) {
  switch (c.kind) {
    case "offer_question":
      return c.detail.question ? t("console.cases.offerQuestionAsked", { question: c.detail.question }) : t("console.cases.offerQuestion")
    case "device_silent":
      return t("console.cases.deviceSilent", { hours: c.detail.hours })
    case "fake_payment":
      return t("console.cases.fakePayment", { amount: formatINR(c.detail.amount), time: formatTime(c.detail.at, locale) })
  }
}

export default function ConsolePage() {
  return (
    <Suspense fallback={<ConsoleSkeleton />}>
      <Console />
    </Suspense>
  )
}

async function Console() {
  const [res, { t, locale }] = await Promise.all([getConsole(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const { data } = res
  const k = data.kpis

  const kpis = [
    { label: t("console.kpis.merchants"), value: <KpiNumber value={k.merchantsWatched} kind="count" />, sub: t("console.kpis.merchantsSub", { count: k.segments }) },
    { label: t("console.kpis.khata"), value: <KpiNumber value={Number(k.khataRecovered)} kind="inr" />, sub: t("console.kpis.khataSub") },
    { label: t("console.kpis.billAlerts"), value: t("console.kpis.pct", { value: k.billAlertsPct }), sub: t("console.kpis.billAlertsSub") },
    { label: t("console.kpis.devices"), value: t("console.kpis.pct", { value: k.devicesRevivedPct }), sub: t("console.kpis.devicesSub") },
    { label: t("console.kpis.offers"), value: <KpiNumber value={k.offersHandedOff} kind="count" />, sub: t("console.kpis.offersSub") },
  ]
  const s = data.safety
  const safetyTiles = [
    { label: t("console.safety.guardrails"), value: s.guardrailActions, sub: t("console.safety.guardrailsSub") },
    { label: t("console.safety.numbers"), value: s.inventedNumbersCaught, sub: t("console.safety.numbersSub") },
    { label: t("console.safety.evals"), value: s.evalPassRatePct === null ? t("console.safety.notRun") : t("console.kpis.pct", { value: s.evalPassRatePct }), sub: t("console.safety.evalsSub") },
    { label: t("console.safety.mcp"), value: s.mcpToolCalls, sub: t("console.safety.mcpSub") },
  ]
  const outcomeVariant = { masked: "success", rejected: "warning", blocked: "danger" } as const
  const sg = (key: "segment" | "device" | "merchants" | "avgSales" | "digitalShare" | "offersViewed") => t(`console.segments.${key}`)

  return (
    <div className="min-h-dvh">
      <header className="bg-primary text-primary-foreground">
        <div className="mx-auto flex max-w-320 flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div>
            <h1 id="content" tabIndex={-1} className="text-h1 outline-none">
              {t("console.title")}
            </h1>
            <p className="text-small text-white/85">{t("console.subtitle", { count: k.merchantsWatched })}</p>
          </div>
          <div className="flex items-center gap-2">
            <p className="inline-flex h-9 items-center rounded-lg border border-white/40 px-3 text-small font-semibold">
              {t("console.period", { days: data.periodDays })}
            </p>
            <ExportButton
              label={t("console.export")}
              filename="saakh-segments.csv"
              rows={[
                [sg("segment"), sg("device"), sg("merchants"), sg("avgSales"), sg("digitalShare"), sg("offersViewed")],
                ...data.segments.map((r) => [r.name, r.device, String(r.merchants), formatINR(r.avgDailySales), r.digitalSharePct === null ? "—" : `${r.digitalSharePct}%`, String(r.offersViewed)]),
              ]}
            />
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-320 flex-col gap-4 px-4 py-4 sm:px-6">
        <section aria-label={t("console.kpis.label")}>
          <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-5">
            {kpis.map((kpi) => (
              <li
                key={kpi.label}
                className="rounded-lg border bg-card p-4 shadow-card"
              >
                <p className="text-small text-muted-foreground">{kpi.label}</p>
                <p className="tabular mt-1 text-h1 text-primary">{kpi.value}</p>
                <p className="text-caption text-muted-foreground">{kpi.sub}</p>
              </li>
            ))}
          </ul>
        </section>

        <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
          <Card>
            <CardHeader>
              <CardTitle>{t("console.segments.title")}</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <Table>
                <TableCaption className="sr-only">{t("console.segments.title")}</TableCaption>
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">{sg("segment")}</TableHead>
                    <TableHead scope="col">{sg("device")}</TableHead>
                    <TableHead scope="col" className="text-right">{sg("merchants")}</TableHead>
                    <TableHead scope="col" className="text-right">{sg("avgSales")}</TableHead>
                    <TableHead scope="col" className="text-right">{sg("digitalShare")}</TableHead>
                    <TableHead scope="col" className="text-right">{sg("offersViewed")}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody className="tabular">
                  {data.segments.map((row) => (
                    <TableRow key={row.name}>
                      <TableHead scope="row" className="font-medium text-foreground">{row.name}</TableHead>
                      <TableCell>{row.device}</TableCell>
                      <TableCell className="text-right">{row.merchants}</TableCell>
                      <TableCell className="text-right">{formatINR(row.avgDailySales)}</TableCell>
                      <TableCell className="text-right">{row.digitalSharePct === null ? "—" : `${row.digitalSharePct}%`}</TableCell>
                      <TableCell className="text-right">{row.offersViewed}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("console.cases.title")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="flex flex-col gap-3">
                {data.cases.map((c) => (
                  <li
                    key={c.id}
                    className={cn("rounded-lg border p-3", c.urgent && "border-saakh-warning/40 bg-saakh-warning/8")}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-semibold text-primary">
                        {c.shopName}, {c.area}
                      </h3>
                      {c.urgent && <Badge variant="warning">{t("console.cases.urgent")}</Badge>}
                    </div>
                    <p className="mt-1 text-small">{caseText(c, t, locale)}</p>
                    <CaseButton
                      label={t(`console.cases.${c.action}`)}
                      shopName={c.shopName}
                      doneMessage={t("console.cases.opened")}
                    />
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>{t("console.safety.title")}</CardTitle>
            <CardAction>
              <Badge variant="info">{t("console.safety.builtWith")}</Badge>
            </CardAction>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {safetyTiles.map((tile) => (
                <li key={tile.label} className="rounded-lg bg-muted p-3">
                  <p className="text-small text-muted-foreground">{tile.label}</p>
                  <p className="tabular mt-1 text-h1 text-primary">
                    {typeof tile.value === "number" ? <KpiNumber value={tile.value} kind="count" /> : tile.value}
                  </p>
                  <p className="text-caption text-muted-foreground">{tile.sub}</p>
                </li>
              ))}
            </ul>
            <div>
              <h3 className="text-small font-semibold text-muted-foreground">{t("console.safety.eventsTitle")}</h3>
              <ul className="mt-1 divide-y">
                {s.events.map((e) => (
                  <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span className="text-small">{e.text}</span>
                    <Badge variant={outcomeVariant[e.outcome]}>{t(`console.safety.outcome.${e.outcome}`)}</Badge>
                  </li>
                ))}
              </ul>
            </div>
          </CardContent>
        </Card>
      </main>
    </div>
  )
}

function ConsoleSkeleton() {
  return (
    <div aria-busy="true">
      <div className="h-20 bg-primary" />
      <div className="mx-auto flex max-w-320 flex-col gap-4 px-4 py-4 sm:px-6">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-5">
          {[0, 1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-28 rounded-lg" />
          ))}
        </div>
        <Skeleton className="h-80 rounded-lg" />
        <Skeleton className="h-64 rounded-lg" />
      </div>
    </div>
  )
}
