"use client"

import { useId, useState } from "react"
import { useRouter } from "next/navigation"
import { CameraIcon, ReceiptTextIcon } from "lucide-react"
import { toast } from "sonner"
import { buttonVariants } from "@/components/ui/button"
import { stockInPhoto } from "@/lib/actions"
import { cn } from "@/lib/utils"
import { useI18n } from "@/i18n/client"

type Kind = "products" | "receipt"

/**
 * "Add stock": a photo of the goods (stock photo reader) or of the distributor receipt (bill
 * reader). Either way Saakh makes a list and opens the bill-review screen; stock goes up only when
 * the merchant confirms there. Native file inputs open the rear camera on phones.
 */
export function StockInButtons() {
  const { t, locale } = useI18n()
  const router = useRouter()
  const [reading, setReading] = useState<Kind | null>(null)

  async function send(kind: Kind, file: File) {
    setReading(kind)
    const form = new FormData()
    form.set("kind", kind)
    form.set("photo", file)
    const r = await stockInPhoto(form)
    setReading(null)
    if (r.ok) router.push(`/${locale}/app/bills/${r.data.billId}`)
    else toast.error(t("stock.photoUnreadable"))
  }

  return (
    <section aria-labelledby="add-stock" className="rounded-lg border bg-card p-4 shadow-card">
      <h2 id="add-stock" className="text-h2 text-primary">{t("stock.addStock")}</h2>
      <p className="mt-1 text-small text-muted-foreground">{t("stock.addStockHint")}</p>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <PhotoInput kind="products" icon={CameraIcon} label={t("stock.photoProducts")} disabled={reading !== null} onPick={send} />
        <PhotoInput kind="receipt" icon={ReceiptTextIcon} label={t("stock.photoReceipt")} disabled={reading !== null} onPick={send} />
      </div>
      <p aria-live="polite" className="mt-2 min-h-5 text-small text-muted-foreground">
        {reading ? t("stock.reading") : null}
      </p>
    </section>
  )
}

function PhotoInput({ kind, icon: Icon, label, disabled, onPick }: {
  kind: Kind
  icon: typeof CameraIcon
  label: string
  disabled: boolean
  onPick: (kind: Kind, file: File) => void
}) {
  const id = useId()
  return (
    <div>
      <input
        id={id}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        capture="environment"
        className="peer sr-only"
        disabled={disabled}
        onChange={(e) => {
          const file = e.target.files?.[0]
          e.target.value = ""
          if (file) onPick(kind, file)
        }}
      />
      <label
        htmlFor={id}
        aria-disabled={disabled}
        className={cn(
          buttonVariants({ variant: kind === "products" ? "default" : "secondary", size: "lg" }),
          "w-full peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-focus-visible:ring-offset-2",
          disabled && "pointer-events-none opacity-50"
        )}
      >
        <Icon aria-hidden="true" />
        {label}
      </label>
    </div>
  )
}
