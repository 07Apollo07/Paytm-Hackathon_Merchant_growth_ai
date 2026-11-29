"use client"

import { cn } from "@/lib/utils"
import { useI18n } from "@/i18n/client"
import type { DataSource } from "@/types/api"

/**
 * Small "Demo" label on every value that came from fixtures or local_mock Paytm tables
 * (CLAUDE.md decision 1, DESIGN.md §5). Hidden only for live Paytm (`mcp`) data.
 */
export function DemoChip({ source, className }: { source: DataSource; className?: string }) {
  const { t } = useI18n()
  if (source === "mcp") return null
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center rounded-full border border-border bg-muted px-2 text-caption text-muted-foreground",
        className
      )}
    >
      <span aria-hidden="true">{t("common.demo")}</span>
      <span className="sr-only">{t("common.demoTitle")}</span>
    </span>
  )
}
