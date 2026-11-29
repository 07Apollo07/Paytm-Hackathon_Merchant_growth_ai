import { cn } from "@/lib/utils"

/**
 * The Saakh arc: the one brand motif. It echoes the cyan arc in Paytm's mark and is the same
 * shape as the eligibility meter, so the brand and the product's core idea read as one.
 * Decorative unless `pct` is given with a label by the caller.
 */
export function SaakhArc({
  pct,
  className,
  track = "rgb(255 255 255 / 0.18)",
  strokeWidth = 10,
}: {
  /** 0–100 fill. Omit for a full decorative arc. */
  pct?: number
  className?: string
  track?: string
  strokeWidth?: number
}) {
  const r = 40
  const len = Math.PI * r
  const fill = pct === undefined ? 100 : Math.min(100, Math.max(0, pct))
  const d = `M ${50 - r} 50 A ${r} ${r} 0 0 1 ${50 + r} 50`
  return (
    <svg viewBox={`0 0 100 ${56 + strokeWidth / 2}`} aria-hidden="true" className={cn("overflow-visible", className)}>
      {pct !== undefined && <path d={d} fill="none" stroke={track} strokeWidth={strokeWidth} strokeLinecap="round" />}
      <path
        d={d}
        fill="none"
        stroke="var(--saakh-cyan)"
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeDasharray={len}
        strokeDashoffset={len * (1 - fill / 100)}
      />
    </svg>
  )
}
