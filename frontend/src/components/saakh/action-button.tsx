"use client"

import { useTransition } from "react"
import { Loader2Icon } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { useI18n } from "@/i18n/client"
import type { ActionResult } from "@/lib/actions"

type ButtonProps = React.ComponentProps<typeof Button>

/**
 * Runs a bound Server Action on tap. Disabled while pending; shows a short toast after.
 * The server re-renders the screen (refresh()), so the change is also visible on the page:
 * a toast is never the only record (DESIGN.md §5). No optimistic updates.
 */
export function ActionButton({
  action,
  successMessage,
  onSuccess,
  children,
  ...props
}: Omit<ButtonProps, "onClick"> & {
  action: () => Promise<ActionResult>
  successMessage?: string
  onSuccess?: () => void
}) {
  const { t } = useI18n()
  const [pending, startTransition] = useTransition()

  return (
    <Button
      {...props}
      disabled={pending || props.disabled}
      aria-busy={pending || undefined}
      onClick={() =>
        startTransition(async () => {
          const result = await action()
          if (result.ok) {
            if (successMessage) toast.success(successMessage)
            onSuccess?.()
          } else {
            toast.error(
              result.error === "invalid"
                ? t("errors.invalid")
                : result.error === "not_allowed"
                  ? t("errors.notAllowed")
                  : t("errors.action")
            )
          }
        })
      }
    >
      {pending && <Loader2Icon aria-hidden="true" className="animate-spin motion-reduce:animate-none" />}
      {children}
    </Button>
  )
}
