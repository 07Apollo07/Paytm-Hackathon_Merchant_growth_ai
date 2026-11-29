"use client"

import { PlayIcon, SquareIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useSpeech } from "@/hooks/use-speech"
import { useI18n } from "@/i18n/client"

/** Reads lines aloud. The same lines are always on screen (DESIGN.md §9). */
export function SpeakButton({
  lines,
  label,
  accessibleLabel,
  variant = "secondary",
  className,
}: {
  lines: string[]
  label: string
  accessibleLabel?: string
  variant?: "secondary" | "outline" | "accent"
  className?: string
}) {
  const { t, locale } = useI18n()
  const { supported, speaking, speak, stop } = useSpeech(locale)
  if (!supported) return null

  return (
    <Button
      variant={variant}
      className={className}
      aria-pressed={speaking}
      onClick={() => (speaking ? stop() : speak(lines))}
    >
      {speaking ? <SquareIcon aria-hidden="true" /> : <PlayIcon aria-hidden="true" />}
      <span aria-hidden={accessibleLabel ? true : undefined}>{speaking ? t("common.stop") : label}</span>
      {accessibleLabel && !speaking && <span className="sr-only">{accessibleLabel}</span>}
    </Button>
  )
}
