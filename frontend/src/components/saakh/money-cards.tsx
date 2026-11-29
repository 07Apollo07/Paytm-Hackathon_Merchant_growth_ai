import { Badge } from "@/components/ui/badge"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { DemoChip } from "@/components/saakh/demo-chip"
import { formatDate, formatINR } from "@/lib/format"
import { cn } from "@/lib/utils"
import { getI18n } from "@/i18n/server"
import type {
  CashFlowDayView,
  CreditHealthView,
  DataSource,
  GrowNudgeView,
  LimitReasonView,
} from "@/types/api"

/** Next 7 days: expected sales, known bills, tight days marked. Labelled "Forecast". */
export async function CashFlowCard({ days, source }: { days: CashFlowDayView[]; source: DataSource }) {
  const { t, locale } = await getI18n()
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("money.cashflow.title")} <DemoChip source={source} />
        </CardTitle>
        <CardAction>
          <Badge variant="info">{t("common.forecast")}</Badge>
        </CardAction>
      </CardHeader>
      <CardContent className="px-0">
        <ol className="divide-y">
          {days.map((day) => (
            <li
              key={day.date}
              className={cn("flex items-center justify-between gap-3 px-4 py-2.5", day.tight && "bg-saakh-warning/8")}
            >
              <div className="min-w-0">
                <p className="font-medium text-primary">
                  {formatDate(day.date, locale, { weekday: "short", day: "numeric", month: "short" })}
                </p>
                <p className="tabular text-small text-muted-foreground">
                  {t("money.cashflow.sales", { amount: formatINR(day.expectedSales) })}
                  {Number(day.knownBills) > 0 && ` · ${t("money.cashflow.bills", { amount: formatINR(day.knownBills) })}`}
                </p>
                {day.note && <p className="text-small font-medium text-saakh-warning">{t(`money.cashflow.${day.note}`)}</p>}
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1">
                <span className="tabular text-small text-primary">
                  {t("money.cashflow.inHand", { amount: formatINR(day.net) })}
                </span>
                <Badge variant={day.tight ? "warning" : "success"}>
                  {day.tight ? t("money.cashflow.tight") : t("money.cashflow.ok")}
                </Badge>
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}

/** Three plain reasons with Strong / Estimate labels (DESIGN.md §5 LimitReasons). */
export async function LimitReasons({ reasons }: { reasons: LimitReasonView[] }) {
  const { t } = await getI18n()
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("money.reasons.title")}</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-col gap-3">
          {reasons.slice(0, 3).map((r) => (
            <li key={r.kind} className="flex items-start justify-between gap-3">
              <span>{t(`money.reasons.${r.kind}`, { value: r.value })}</span>
              <Badge variant={r.strength === "strong" ? "success" : "warning"}>
                {r.strength === "strong" ? t("common.strong") : t("common.estimate")}
              </Badge>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  )
}

/** "Take ₹X more a day → offers up to ₹Y" + progress. Always labelled "Estimate". */
export async function GrowNudge({ nudge }: { nudge: GrowNudgeView }) {
  const { t } = await getI18n()
  return (
    <Card className="border-saakh-cyan/50">
      <CardHeader>
        <CardTitle>{t("money.nudge.title", { amount: formatINR(nudge.targetUpTo) })}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p>{t("money.nudge.body", { amount: formatINR(nudge.extraPerDay), weeks: nudge.weeks })}</p>
        <Progress value={nudge.progressPct} aria-label={t("money.nudge.progress")} />
        <p className="text-small text-muted-foreground">{t("money.nudge.note")}</p>
      </CardContent>
    </Card>
  )
}

/** Credit standing in words, and 2–3 things that improve it. No bureau jargon. */
export async function CreditHealthCard({ health }: { health: CreditHealthView }) {
  const { t } = await getI18n()
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("money.credit.title")}</CardTitle>
        <CardDescription className="text-body text-foreground">{t(`money.credit.${health.standing}`)}</CardDescription>
      </CardHeader>
      <CardContent>
        <h3 className="text-small font-semibold text-muted-foreground">{t("money.credit.improve")}</h3>
        <ul className="mt-1 flex list-disc flex-col gap-1 pl-5">
          {health.improvements.slice(0, 3).map((key) => (
            <li key={key}>{t(`money.credit.${key}`)}</li>
          ))}
        </ul>
      </CardContent>
    </Card>
  )
}
