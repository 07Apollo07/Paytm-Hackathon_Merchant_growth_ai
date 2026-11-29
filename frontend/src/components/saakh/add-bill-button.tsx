"use client"

import { useId } from "react"
import { CameraIcon } from "lucide-react"
import { toast } from "sonner"
import { buttonVariants } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { useI18n } from "@/i18n/client"

/**
 * "Add a bill" opens the rear camera (or the file picker on desktop) via a native file input.
 * Upload + OCR is the API's job (POST /bills with the photo); until that endpoint exists the
 * demo points the merchant to the bill already waiting for review.
 */
export function AddBillButton() {
  const { t } = useI18n()
  const id = useId()
  return (
    <div>
      <input
        id={id}
        type="file"
        accept="image/*"
        capture="environment"
        className="peer sr-only"
        onChange={(e) => {
          if (e.target.files?.length) toast.info(t("stock.photoPicked"))
          e.target.value = ""
        }}
      />
      <label
        htmlFor={id}
        className={cn(
          buttonVariants({ size: "lg" }),
          "w-full peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-focus-visible:ring-offset-2"
        )}
      >
        <CameraIcon aria-hidden="true" />
        {t("stock.addBill")}
      </label>
      <p className="mt-2 text-small text-muted-foreground">{t("stock.addBillHint")}</p>
    </div>
  )
}
