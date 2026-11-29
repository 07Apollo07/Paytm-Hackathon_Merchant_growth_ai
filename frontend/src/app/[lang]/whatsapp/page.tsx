import type { Metadata } from "next"
import { Suspense } from "react"
import { MicIcon, PlayIcon } from "lucide-react"
import { DemoChip } from "@/components/saakh/demo-chip"
import { ErrorState } from "@/components/saakh/error-state"
import { NotEligibleChatCard } from "@/components/saakh/not-eligible-chat-card"
import { Skeleton } from "@/components/ui/skeleton"
import { getWhatsApp } from "@/lib/api/queries"
import { isLocale } from "@/i18n/config"
import { getI18n } from "@/i18n/server"
import { cn } from "@/lib/utils"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: `WhatsApp · ${t("whatsapp.title")}` }
}

/** WhatsApp simulator (DESIGN.md §11): Raju's voice question and the eligibility reply. */
export default function WhatsAppPage() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-120 flex-col bg-muted">
      <Suspense fallback={<Skeleton aria-busy="true" className="m-4 h-96 rounded-lg" />}>
        <Thread />
      </Suspense>
    </div>
  )
}

async function Thread() {
  const [res, { t }] = await Promise.all([getWhatsApp(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const { data, source } = res
  const conversationLang = isLocale(data.conversationLanguage)
    ? t(`lang.names.${data.conversationLanguage}`)
    : data.conversationLanguage

  return (
    <>
      <header className="flex items-center gap-3 bg-primary px-4 py-3 text-primary-foreground">
        <span aria-hidden="true" className="flex size-11 items-center justify-center rounded-full bg-accent text-h2 font-bold text-accent-foreground">
          S
        </span>
        <div className="min-w-0 flex-1">
          <h1 id="content" tabIndex={-1} className="text-h2 font-semibold outline-none">
            {t("whatsapp.title")}
          </h1>
          <p className="truncate text-small text-white/85">
            {t("whatsapp.subtitle", { name: data.merchant.name, kind: data.merchant.kind, area: data.merchant.area })}
          </p>
        </div>
        <DemoChip source={source} className="border-white/30 bg-white/15 text-white" />
      </header>

      <main className="flex-1 px-3 py-4">
        <p className="mx-auto mb-3 w-fit rounded-full bg-card px-3 py-1 text-caption text-muted-foreground">
          {t("whatsapp.banner", { lang: conversationLang })}
        </p>
        <ol className="flex flex-col gap-3">
          {data.messages.map((m) => {
            if (m.kind === "eligibility") {
              return m.eligibility.status === "not_eligible_yet" && m.eligibility.reason.kind === "history_months" ? (
                <NotEligibleChatCard
                  key={m.id}
                  have={m.eligibility.reason.have}
                  need={m.eligibility.reason.need}
                  alertsOn={data.alertsOn}
                />
              ) : null
            }
            const mine = m.sender === "merchant"
            return (
              <li
                key={m.id}
                className={cn(
                  "max-w-[85%] rounded-lg px-4 py-3",
                  mine ? "self-end bg-saakh-success/12" : "self-start bg-card shadow-card"
                )}
              >
                <span className="sr-only">{mine ? t("whatsapp.you") : t("whatsapp.saakh")}: </span>
                {m.kind === "voice" && (
                  <p className="mb-1 flex items-center gap-2 text-small text-muted-foreground">
                    <PlayIcon aria-hidden="true" className="size-4" />
                    {t("whatsapp.voice", { sec: m.durationSec })}
                  </p>
                )}
                <p>{m.kind === "voice" ? `“${m.transcript}”` : m.text}</p>
              </li>
            )
          })}
        </ol>
      </main>

      <footer className="sticky bottom-0 flex items-center gap-2 bg-muted px-3 py-3">
        <label htmlFor="wa-input" className="sr-only">
          {t("whatsapp.input")}
        </label>
        <input
          id="wa-input"
          disabled
          placeholder={t("whatsapp.input")}
          className="h-12 flex-1 rounded-full border bg-card px-4 text-body disabled:opacity-70"
        />
        <span
          aria-hidden="true"
          className="flex size-12 items-center justify-center rounded-full bg-primary text-primary-foreground"
        >
          <MicIcon className="size-5" />
        </span>
      </footer>
    </>
  )
}
