import { Suspense } from "react"
import { SparklesIcon } from "lucide-react"
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { DemoChip } from "@/components/saakh/demo-chip"
import { SpeakButton } from "@/components/saakh/speak-button"
import { getAiBrief } from "@/lib/api/queries"
import { briefLines } from "@/lib/brief"
import { getI18n } from "@/i18n/server"
import type { BriefItem, DataSource } from "@/types/api"

/**
 * Today's 3–5 points. The template sentences (lib/brief.ts) show at once; the Brief Narrator's
 * version, in the AI's own words, replaces them when it arrives. The AI gets the same items the
 * template uses, and its reply is guardrail-checked on the server (no number it wasn't given).
 * If the AI is off, slow or rejected, the template simply stays.
 */
export async function MorningBrief({ items, source }: { items: BriefItem[]; source: DataSource }) {
  const { t, locale } = await getI18n()
  const lines = briefLines(items.slice(0, 5), t, locale)
  const template = <BriefCard lines={lines} source={source} />
  if (items.length === 0) return template
  return (
    <Suspense fallback={template}>
      <AiBrief language={locale} fallback={template} source={source} />
    </Suspense>
  )
}

async function AiBrief({ language, fallback, source }: { language: string; fallback: React.ReactNode; source: DataSource }) {
  const res = await getAiBrief(language).catch((error) => {
    console.error("[saakh] AI brief failed", error)
    return null
  })
  const text = res?.data.source === "ai" ? res.data.text?.trim() : null
  if (!text) return fallback
  return <BriefCard paragraph={text} source={source} />
}

async function BriefCard({ lines, paragraph, source }: { lines?: string[]; paragraph?: string; source: DataSource }) {
  const { t } = await getI18n()
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("brief.title")} <DemoChip source={source} />
        </CardTitle>
        <CardAction>
          <SpeakButton lines={paragraph ? [paragraph] : lines ?? []} label={t("brief.play")} accessibleLabel={t("brief.playLabel")} />
        </CardAction>
      </CardHeader>
      <CardContent>
        {paragraph ? (
          <>
            <p className="text-body">{paragraph}</p>
            <p className="mt-2 flex items-center gap-1.5 text-small text-muted-foreground">
              <SparklesIcon aria-hidden="true" className="size-4" />
              {t("brief.aiWritten")}
            </p>
          </>
        ) : (
          <ul className="flex list-disc flex-col gap-1.5 pl-5 marker:text-muted-foreground">
            {(lines ?? []).map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}
