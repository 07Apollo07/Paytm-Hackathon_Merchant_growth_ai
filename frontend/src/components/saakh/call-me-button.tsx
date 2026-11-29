"use client"

import { PhoneIcon } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { useI18n } from "@/i18n/client"

/**
 * "Call me" after the voice steps (DESIGN.md §5 DeviceHealthCard). Raising the support ticket
 * is an API job (POST /devices/{id}/tickets, not built yet); for now it confirms the request.
 */
export function CallMeButton() {
  const { t } = useI18n()
  return (
    <Button variant="outline" size="lg" className="flex-1" onClick={() => toast.info(t("device.callRequested"))}>
      <PhoneIcon aria-hidden="true" />
      {t("device.callMe")}
    </Button>
  )
}
