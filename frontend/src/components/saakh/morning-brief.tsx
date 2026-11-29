import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { DemoChip } from "@/components/saakh/demo-chip"
import { SpeakButton } from "@/components/saakh/speak-button"
import { briefLines } from "@/lib/brief"
import { getI18n } from "@/i18n/server"
import type { BriefItem, DataSource } from "@/types/api"

/** Today's 3–5 points. Mirrors exactly what the Soundbox says (DESIGN.md §5). */
export async function MorningBrief({ items, source }: { items: BriefItem[]; source: DataSource }) {
  const { t, locale } = await getI18n()
  const lines = briefLines(items.slice(0, 5), t, locale)
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("brief.title")} <DemoChip source={source} />
        </CardTitle>
        <CardAction>
          <SpeakButton lines={lines} label={t("brief.play")} accessibleLabel={t("brief.playLabel")} />
        </CardAction>
      </CardHeader>
      <CardContent>
        <ul className="flex list-disc flex-col gap-1.5 pl-5 marker:text-muted-foreground">
          {lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </CardContent>
    </Card>
  )
}
