import type { Metadata } from "next"
import { Suspense } from "react"
import { MicIcon } from "lucide-react"
import { PageHeader } from "@/components/layout/page-header"
import { DemoChip } from "@/components/saakh/demo-chip"
import { ErrorState } from "@/components/saakh/error-state"
import { KhataEntry } from "@/components/saakh/khata-entry"
import { KhataReminder } from "@/components/saakh/khata-reminder"
import { Skeleton } from "@/components/ui/skeleton"
import { getKhata } from "@/lib/api/queries"
import { formatDate, formatINR } from "@/lib/format"
import { cn } from "@/lib/utils"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("khata.title") }
}

/** Khata (DESIGN.md §11): total owed → customers, oldest first → KhataEntry → KhataReminder. */
export default async function KhataPage() {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("khata.title")} />
      <Suspense fallback={<KhataSkeleton />}>
        <Khata />
      </Suspense>
    </>
  )
}

async function Khata() {
  const [res, { t, locale }] = await Promise.all([getKhata(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const { data: khata, source } = res

  return (
    <div className="flex flex-col gap-3 px-4 pt-4">
      <section aria-labelledby="khata-total" className="flex items-start justify-between gap-3 rounded-lg border bg-card p-4 shadow-card">
        <div>
          <h2 id="khata-total" className="flex items-center gap-2 text-body text-muted-foreground">
            {t("khata.owe")} <DemoChip source={source} />
          </h2>
          <p className="tabular text-display text-primary">{formatINR(khata.totalOwed)}</p>
        </div>
        <p className="max-w-36 text-right text-small font-semibold text-saakh-success">
          {t("khata.recovered", { amount: formatINR(khata.recoveredThisMonth) })}
        </p>
      </section>

      {khata.lastHeard && (
        <div
          role="status"
          className="flex items-center gap-3 rounded-lg border border-saakh-cyan/40 bg-secondary p-4"
        >
          <span className="flex size-12 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
            <MicIcon aria-hidden="true" className="size-5" />
          </span>
          <div className="min-w-0">
            <p className="text-small text-muted-foreground">{t("khata.heard")}</p>
            <p className="font-bold text-primary">&ldquo;{khata.lastHeard.transcript}&rdquo;</p>
            <p className="text-small text-muted-foreground">
              {khata.lastHeard.confirmationSent
                ? t("khata.savedSent", { name: khata.lastHeard.customerName })
                : t("khata.saved")}
            </p>
          </div>
        </div>
      )}

      <section aria-labelledby="khata-list" className="rounded-lg border bg-card shadow-card">
        <h2 id="khata-list" className="px-4 pt-4 pb-1 text-h2 text-primary">
          {t("khata.listTitle")}
        </h2>
        <ul className="divide-y">
          {khata.customers.map((c) => (
            <li key={c.entryId} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="font-semibold text-primary">{c.name}</p>
                <p
                  className={cn(
                    "text-small",
                    c.daysOwed >= 7 ? "font-medium text-saakh-warning" : "text-muted-foreground"
                  )}
                >
                  {c.daysOwed === 0 ? t("khata.today") : t("khata.days", { count: c.daysOwed })}
                  {!c.optedIn && ` · ${t("khata.notOptedIn")}`}
                  {c.nextReminderAllowedOn &&
                    ` · ${t("khata.nextReminder", { date: formatDate(c.nextReminderAllowedOn, locale) })}`}
                </p>
              </div>
              <span className="tabular shrink-0 text-h2 font-bold text-primary">{formatINR(c.amount)}</span>
            </li>
          ))}
        </ul>
      </section>

      <KhataEntry />

      {khata.reminderDraft ? (
        <KhataReminder draft={khata.reminderDraft} />
      ) : (
        <p className="px-1 text-small text-muted-foreground">{t("khata.noDraft")}</p>
      )}
    </div>
  )
}

function KhataSkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-3 px-4 pt-4">
      <Skeleton className="h-24 rounded-lg" />
      <Skeleton className="h-20 rounded-lg" />
      <Skeleton className="h-56 rounded-lg" />
      <Skeleton className="h-64 rounded-lg" />
    </div>
  )
}
