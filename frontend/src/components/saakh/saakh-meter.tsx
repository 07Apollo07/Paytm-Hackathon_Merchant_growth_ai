"use client"

import { useEffect, useRef, useState } from "react"
import { useInView } from "motion/react"
import CountUp from "@/components/saakh/count-up"
import { useHydrated } from "@/hooks/use-hydrated"
import { useSessionStore } from "@/stores/session"
import { formatINR } from "@/lib/format"
import { useI18n } from "@/i18n/client"
import type { Numeric } from "@/types/schema"

const R = 80
const ARC = Math.PI * R

/**
 * Semicircle meter: eligibility today and the next level (DESIGN.md §5).
 * - Server HTML carries the real figure (LCP, no-JS, screen readers): never a placeholder ₹0.
 * - After hydration the figure counts up once per session (CountUp); later views start at the
 *   final value, so nothing moves. Reduced-motion users see it static (CountUp handles that).
 * - Motion/CountUp ship only in this route's chunk, since only the Money tab imports this file.
 */
export function SaakhMeter({
  upTo,
  upToValue,
  nextLevel,
  meterPct,
}: {
  upTo: Numeric
  upToValue: number
  nextLevel: Numeric | null
  meterPct: number
}) {
  const { t } = useI18n()
  const hydrated = useHydrated()
  // CountUp shows its start value until it begins, so mount it only once the meter is
  // on screen. Until then the real figure is shown: never a placeholder ₹0.
  const ref = useRef<HTMLParagraphElement>(null)
  const inView = useInView(ref, { once: true })
  // Read once at mount: was the count-up already shown this session?
  const [alreadyShown] = useState(() => useSessionStore.getState().meterAnimated)
  const markAnimated = useSessionStore((s) => s.markMeterAnimated)
  useEffect(() => markAnimated(), [markAnimated])

  const pct = Math.min(100, Math.max(0, meterPct))
  const label = formatINR(upTo)

  return (
    <div className="flex flex-col items-center">
      <svg
        viewBox="0 0 200 110"
        className="w-full max-w-64"
        role="img"
        aria-label={`${t("money.eligibility.meterLabel")}: ${pct}%`}
      >
        <path d={`M 20 100 A ${R} ${R} 0 0 1 180 100`} fill="none" stroke="var(--muted)" strokeWidth="14" strokeLinecap="round" />
        <path
          d={`M 20 100 A ${R} ${R} 0 0 1 180 100`}
          fill="none"
          stroke="var(--saakh-cyan)"
          strokeWidth="14"
          strokeLinecap="round"
          strokeDasharray={ARC}
          strokeDashoffset={ARC * (1 - pct / 100)}
        />
      </svg>
      <p className="-mt-14 text-small text-muted-foreground">{t("money.eligibility.upTo")}</p>
      <p ref={ref} className="tabular text-display text-primary">
        <span className="sr-only">{label}</span>
        <span aria-hidden="true">
          {hydrated && inView && !alreadyShown ? (
            <CountUp to={upToValue} duration={0.9} trigger="load" formatter={formatINR} />
          ) : (
            label
          )}
        </span>
      </p>
      {nextLevel !== null && (
        <p className="mt-1 text-small text-muted-foreground">
          {t("money.eligibility.nextLevel", { amount: formatINR(nextLevel) })}
        </p>
      )}
    </div>
  )
}
