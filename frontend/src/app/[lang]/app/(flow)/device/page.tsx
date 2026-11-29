import type { Metadata } from "next"
import { Suspense } from "react"
import { BatteryMediumIcon, SignalIcon, Volume2Icon, VolumeXIcon } from "lucide-react"
import { PageHeader } from "@/components/layout/page-header"
import { StickyActionBar, StickyActionSpacer } from "@/components/layout/sticky-action-bar"
import { CallMeButton } from "@/components/saakh/call-me-button"
import { DemoChip } from "@/components/saakh/demo-chip"
import { SpeakButton } from "@/components/saakh/speak-button"
import { Badge } from "@/components/ui/badge"
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { getDevice } from "@/lib/api/queries"
import { formatINR, formatTime } from "@/lib/format"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("device.title") }
}

/** Device (DESIGN.md §11): DeviceHealthCard → ValueReport. Primary action: Fix now (voice steps first, then Call me). */
export default async function DevicePage() {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("device.title")} backHref="/app" />
      <Suspense fallback={<DeviceSkeleton />}>
        <Device />
      </Suspense>
    </>
  )
}

async function Device() {
  const [res, { t, locale }] = await Promise.all([getDevice(), getI18n()])
  // 404: this shop has a QR code or payment gateway only — nothing to diagnose.
  if (!res) return <p className="mx-4 mt-6 rounded-lg border bg-card p-4 shadow-card">{t("device.none")}</p>
  const { data, source } = res
  const d = data.device
  const steps = data.fixSteps.map((s) => t(`device.steps.${s}`))

  return (
    <>
      <div className="flex flex-col gap-3 px-4 pt-4">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              {t(`device.${d.type}`)} <DemoChip source={source} />
            </CardTitle>
            <CardAction>
              <Badge variant={d.state === "working" ? "success" : "warning"}>{t(`header.device.${d.state}`)}</Badge>
            </CardAction>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <ul className="grid grid-cols-2 gap-2 text-small">
              {d.batteryPct !== null && (
                <li className="flex items-center gap-2 rounded-lg bg-muted p-3">
                  <BatteryMediumIcon aria-hidden="true" className="size-5 text-primary" />
                  {t("device.battery", { pct: d.batteryPct })}
                </li>
              )}
              <li className="flex items-center gap-2 rounded-lg bg-muted p-3">
                <SignalIcon aria-hidden="true" className="size-5 text-primary" />
                {t(`device.network.${d.network}`)}
              </li>
              <li className="flex items-center gap-2 rounded-lg bg-muted p-3">
                {d.announcements === "on" ? (
                  <Volume2Icon aria-hidden="true" className="size-5 text-primary" />
                ) : (
                  <VolumeXIcon aria-hidden="true" className="size-5 text-saakh-warning" />
                )}
                {t(`device.announcements.${d.announcements}`)}
              </li>
              {d.volumePct !== null && (
                <li className="flex items-center gap-2 rounded-lg bg-muted p-3">
                  <Volume2Icon aria-hidden="true" className="size-5 text-primary" />
                  {t("device.volume", { pct: d.volumePct })}
                </li>
              )}
            </ul>
            {d.lastPaymentAnnounced && (
              <p className="text-small text-muted-foreground">
                {t("device.lastPayment", {
                  amount: formatINR(d.lastPaymentAnnounced.amount),
                  time: formatTime(d.lastPaymentAnnounced.at, locale),
                })}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t("device.fixTitle")}</CardTitle>
          </CardHeader>
          <CardContent>
            {steps.length > 0 ? (
              <ol className="flex list-decimal flex-col gap-2 pl-5">
                {steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
            ) : (
              <p>{t("device.allGood")}</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t("device.value.title")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-1">
            <p>{t("device.value.sales", { amount: formatINR(data.valueReport.digitalSales) })}</p>
            <p className="text-small text-muted-foreground">
              {t("device.value.payments", { count: data.valueReport.payments })}
            </p>
            {data.valueReport.eligibilityEffect !== null && (
              <p className="font-medium text-saakh-success">
                {t("device.value.effect", { amount: formatINR(data.valueReport.eligibilityEffect) })}
              </p>
            )}
          </CardContent>
        </Card>
        <StickyActionSpacer />
      </div>

      <StickyActionBar>
        {steps.length > 0 && (
          <SpeakButton lines={steps} label={t("device.fixNow")} variant="accent" className="h-12 flex-1" />
        )}
        <CallMeButton />
      </StickyActionBar>
    </>
  )
}

function DeviceSkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-3 px-4 pt-4">
      <Skeleton className="h-48 rounded-lg" />
      <Skeleton className="h-40 rounded-lg" />
      <Skeleton className="h-32 rounded-lg" />
    </div>
  )
}
