import { cn } from "@/lib/utils"

/**
 * Primary action within thumb reach on decision screens (DESIGN.md §4).
 * Pair with <StickyActionSpacer /> at the end of the page so content isn't hidden.
 */
export function StickyActionBar({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-40 border-t bg-card pb-[env(safe-area-inset-bottom)]">
      <div className={cn("mx-auto flex max-w-120 items-center gap-3 px-4 py-3", className)}>{children}</div>
    </div>
  )
}

export function StickyActionSpacer() {
  return <div aria-hidden="true" className="h-24" />
}
