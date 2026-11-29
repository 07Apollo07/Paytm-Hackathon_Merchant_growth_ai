"use client"

import { useRouter } from "next/navigation"
import { useTransition } from "react"
import { CloudOffIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useI18n } from "@/i18n/client"

/**
 * "What happened + what to do next" (DESIGN.md §8). `reset` comes from an error boundary;
 * otherwise "Try again" re-requests the page from the server.
 */
export function ErrorState({ message, reset }: { message: string; reset?: () => void }) {
  const { t } = useI18n()
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  return (
    <div role="alert" className="mx-4 mt-6 flex flex-col items-start gap-3 rounded-lg border bg-card p-4 shadow-card">
      <CloudOffIcon aria-hidden="true" className="size-6 text-muted-foreground" />
      <p className="text-body">{message}</p>
      <Button
        variant="outline"
        disabled={pending}
        onClick={() => startTransition(() => (reset ? reset() : router.refresh()))}
      >
        {t("common.retry")}
      </Button>
    </div>
  )
}
