"use client"

import { useEffect } from "react"
import { PlayIcon, SquareIcon, Volume2Icon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useSpeech } from "@/hooks/use-speech"
import { cn } from "@/lib/utils"
import { useEventStore } from "@/stores/events"
import { useI18n } from "@/i18n/client"
import type { SoundboxEventView } from "@/types/api"

export type SoundboxEventLine = SoundboxEventView & { text: string; time: string }

/**
 * Emulated Soundbox: screen, speaker state and event log, driven by the event store
 * (DESIGN.md §5). What it says is always shown as text too (aria-live="polite").
 */
export function SoundboxDisplay({ events, briefLines }: { events: SoundboxEventLine[]; briefLines: string[] }) {
  const { t, locale } = useI18n()
  const { speaking, speak, stop } = useSpeech(locale)
  const seed = useEventStore((s) => s.seed)
  const said = useEventStore((s) => s.speaking)
  const setSaid = useEventStore((s) => s.setSpeaking)

  useEffect(() => {
    seed(events)
  }, [events, seed])

  useEffect(() => {
    if (!speaking) setSaid(null)
  }, [speaking, setSaid])

  const latest = events[0]
  const screenText = said ?? latest?.text ?? t("soundbox.ready")

  function play(lines: string[]) {
    setSaid(lines.join(" "))
    speak(lines)
  }

  return (
    <div className="flex flex-col gap-4">
      <figure className="mx-auto w-full max-w-72 rounded-2xl bg-primary p-4 shadow-card">
        <figcaption className="sr-only">{t("soundbox.screen")}</figcaption>
        <div className="flex min-h-32 items-center rounded-lg bg-secondary p-3">
          <p aria-live="polite" className={cn("text-body font-semibold text-primary", latest?.type === "fake_payment" && !said && "text-saakh-danger")}>
            {screenText}
          </p>
        </div>
        <div className="mt-3 flex items-center justify-between text-small text-white/85">
          <span className="inline-flex items-center gap-2">
            <Volume2Icon aria-hidden="true" className={cn("size-5", speaking && "text-saakh-cyan")} />
            {speaking ? t("soundbox.speaking") : t("soundbox.ready")}
          </span>
          <span aria-hidden="true" className="flex gap-1">
            {[0, 1, 2, 3, 4].map((i) => (
              <span key={i} className="size-1.5 rounded-full bg-white/40" />
            ))}
          </span>
        </div>
      </figure>

      <Button variant="secondary" size="lg" aria-pressed={speaking} onClick={() => (speaking ? stop() : play(briefLines))}>
        {speaking ? <SquareIcon aria-hidden="true" /> : <PlayIcon aria-hidden="true" />}
        {speaking ? t("common.stop") : t("soundbox.playBrief")}
      </Button>

      <section aria-labelledby="sb-log" className="rounded-lg border bg-card shadow-card">
        <h2 id="sb-log" className="px-4 pt-4 pb-1 text-h2 text-primary">
          {t("soundbox.log")}
        </h2>
        <ol className="divide-y">
          {events.map((e) => (
            <li key={e.id}>
              <button
                type="button"
                onClick={() => play([e.text])}
                className="flex min-h-12 w-full items-center justify-between gap-3 px-4 py-2 text-left hover:bg-muted"
              >
                <span className={cn(e.type === "fake_payment" && "font-semibold text-saakh-danger")}>{e.text}</span>
                <span className="tabular shrink-0 text-small text-muted-foreground">{e.time}</span>
              </button>
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}
