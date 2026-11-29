"use client"

import CountUp from "@/components/saakh/count-up"
import { useHydrated } from "@/hooks/use-hydrated"
import { formatINR } from "@/lib/format"

/**
 * Console KPI that counts up once (DESIGN.md §6). Server HTML has the real value; the
 * count-up starts after hydration. Motion ships only in the console route's chunk.
 */
export function KpiNumber({ value, kind }: { value: number; kind: "count" | "inr" }) {
  const hydrated = useHydrated()
  const label = kind === "inr" ? formatINR(value) : String(value)
  return (
    <>
      <span className="sr-only">{label}</span>
      <span aria-hidden="true">
        {hydrated ? <CountUp to={value} duration={1} trigger="load" formatter={kind === "inr" ? formatINR : undefined} /> : label}
      </span>
    </>
  )
}
