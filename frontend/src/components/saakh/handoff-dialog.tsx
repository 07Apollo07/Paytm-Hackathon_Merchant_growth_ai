"use client"

import { useTransition } from "react"
import { toast } from "sonner"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { handOffToLender } from "@/lib/actions"
import { useOffersStore } from "@/stores/offers"
import { useI18n } from "@/i18n/client"

/**
 * Leaving Saakh for the lending partner's own journey (DESIGN.md §5, §11 Hand-off).
 * Saakh records the choice and opens the lender's page. It never books a loan or moves money.
 */
export function HandoffDialog({
  offerId,
  lender,
  handoffUrl,
}: {
  offerId: string
  lender: string
  handoffUrl: string
}) {
  const { t } = useI18n()
  const [pending, startTransition] = useTransition()
  const viewOffer = useOffersStore((s) => s.viewOffer)
  const markHandedOff = useOffersStore((s) => s.markHandedOff)

  function onContinue() {
    // Open synchronously inside the tap so pop-up blockers allow it. (Passing "noopener"
    // would make window.open return null, so sever the opener by hand instead.)
    const tab = window.open("about:blank", "_blank")
    if (tab) tab.opener = null
    startTransition(async () => {
      const result = await handOffToLender(offerId)
      if (result.ok) {
        markHandedOff()
        if (tab) tab.location.href = handoffUrl
        else window.location.assign(handoffUrl)
        toast.success(t("handoff.done", { lender }))
      } else {
        tab?.close()
        toast.error(t("errors.action"))
      }
    })
  }

  return (
    <AlertDialog onOpenChange={(open) => open && viewOffer(offerId)}>
      <AlertDialogTrigger asChild>
        <Button size="lg" className="w-full">
          {t("offers.continue", { lender })}
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle className="text-h2 text-primary">{t("handoff.title", { lender })}</AlertDialogTitle>
          <AlertDialogDescription className="text-body">{t("handoff.body", { lender })}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel className="h-11">{t("common.notNow")}</AlertDialogCancel>
          <AlertDialogAction className="h-11" disabled={pending} onClick={onContinue}>
            {t("handoff.continue")}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
