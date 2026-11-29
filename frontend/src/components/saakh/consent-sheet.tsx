"use client"

import { ShieldCheckIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { SpeakButton } from "@/components/saakh/speak-button"
import { useI18n } from "@/i18n/client"

const SCOPES = ["payments", "khata", "credit", "seasonal"] as const

/**
 * What Saakh reads, why, and how to turn it off (DESIGN.md §5 ConsentSheet), with voice
 * playback for each line. Consent is recorded per scope by the API (consent_records).
 */
export function ConsentSheet() {
  const { t } = useI18n()
  return (
    <Sheet>
      <SheetTrigger asChild>
        <Button variant="link" className="self-center">
          <ShieldCheckIcon aria-hidden="true" />
          {t("money.consentLink")}
        </Button>
      </SheetTrigger>
      <SheetContent side="bottom" closeLabel={t("common.close")}>
        <SheetHeader>
          <SheetTitle className="text-h2 text-primary">{t("consent.title")}</SheetTitle>
          <SheetDescription>{t("consent.intro")}</SheetDescription>
        </SheetHeader>
        <ul className="flex flex-col gap-3 px-4">
          {SCOPES.map((scope) => (
            <li key={scope} className="flex items-start justify-between gap-3 rounded-lg bg-muted p-3">
              <p>{t(`consent.${scope}`)}</p>
              <SpeakButton
                lines={[t(`consent.${scope}`)]}
                label={t("common.listen")}
                variant="outline"
                className="shrink-0"
              />
            </li>
          ))}
        </ul>
        <SheetFooter className="px-4 pb-6">
          <p className="text-small text-muted-foreground">{t("consent.revoke")}</p>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
