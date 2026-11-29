import Link from "next/link"
import type { LucideIcon } from "lucide-react"
import { cn } from "@/lib/utils"

/**
 * One of Home's "today" cards, in the Paytm app's vernacular: an icon tile, a label, one
 * fact. The whole card is one link (one action). The label is always a word; tone only
 * tints it. Cards arrive in order: the app's single entrance moment (DESIGN.md §6).
 */
export function TopCard({
  href,
  label,
  title,
  detail,
  icon: Icon,
  tone = "info",
  index = 0,
}: {
  href: string
  label: string
  title: string
  detail: string
  icon: LucideIcon
  tone?: "info" | "warning"
  index?: number
}) {
  return (
    <Link
      href={href}
      style={{ "--arrive-index": index } as React.CSSProperties}
      className="flex min-h-32 animate-arrive flex-col rounded-lg border bg-card p-4 shadow-card transition-colors hover:border-saakh-link/40"
    >
      <span
        aria-hidden="true"
        className={cn(
          "mb-3 flex size-10 items-center justify-center rounded-lg",
          tone === "warning" ? "bg-saakh-warning/10 text-saakh-warning" : "bg-secondary text-saakh-link"
        )}
      >
        <Icon className="size-5" />
      </span>
      <span className={cn("text-small font-semibold", tone === "warning" ? "text-saakh-warning" : "text-saakh-link")}>
        {label}
      </span>
      <span className="mt-0.5 text-h2 font-bold text-primary">{title}</span>
      <span className="mt-0.5 text-small text-muted-foreground">{detail}</span>
    </Link>
  )
}
