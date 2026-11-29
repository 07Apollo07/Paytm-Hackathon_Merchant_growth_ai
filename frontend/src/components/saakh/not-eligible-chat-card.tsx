"use client"

import { useState } from "react"
import { BellIcon } from "lucide-react"
import { Progress } from "@/components/ui/progress"
import { ActionButton } from "@/components/saakh/action-button"
import { Button } from "@/components/ui/button"
import { turnOnEligibilityAlerts } from "@/lib/actions"
import { useI18n } from "@/i18n/client"

/**
 * WhatsApp "Not eligible yet" card for Raju (Mock Screens p.5). Progress in words + bar,
 * then two choices. Never says "rejected".
 */
export function NotEligibleChatCard({ have, need, alertsOn }: { have: number; need: number; alertsOn: boolean }) {
  const { t } = useI18n()
  const [askedHow, setAskedHow] = useState(false)
  const id = "raju-progress"

  return (
    <>
      <li className="max-w-[85%] self-start overflow-hidden rounded-lg border bg-card shadow-card">
        <div className="p-4">
          <p className="text-small text-muted-foreground">{t("notEligible.progressLabel")}</p>
          <p id={id} className="mt-1 text-h2 font-bold text-primary">
            {t("notEligible.progress", { have, need })}
          </p>
          <Progress className="mt-2" value={Math.round((have / need) * 100)} aria-labelledby={id} />
          <p className="mt-3">{t("notEligible.whatToDo")}</p>
        </div>
        <div className="grid grid-cols-2 divide-x border-t">
          {alertsOn ? (
            <p role="status" className="flex min-h-12 items-center justify-center gap-1 text-small font-semibold text-saakh-success">
              <BellIcon aria-hidden="true" className="size-4" /> {t("notEligible.alertsOn")}
            </p>
          ) : (
            <ActionButton
              variant="ghost"
              className="h-12 rounded-none text-saakh-link"
              action={turnOnEligibilityAlerts}
              successMessage={t("notEligible.alertsOn")}
            >
              {t("notEligible.alerts")}
            </ActionButton>
          )}
          <Button
            variant="ghost"
            className="h-12 rounded-none text-saakh-link"
            disabled={askedHow}
            onClick={() => setAskedHow(true)}
          >
            {t("notEligible.howTo")}
          </Button>
        </div>
      </li>
      {askedHow && (
        <>
          <li className="max-w-[85%] self-end rounded-lg bg-saakh-success/12 px-4 py-2 font-semibold">
            <span className="sr-only">{t("whatsapp.you")}: </span>
            {t("notEligible.howTo")}
          </li>
          <li aria-live="polite" className="max-w-[85%] self-start rounded-lg bg-card px-4 py-3 shadow-card">
            <span className="sr-only">{t("whatsapp.saakh")}: </span>
            {t("notEligible.howToBody")}
          </li>
        </>
      )}
    </>
  )
}
