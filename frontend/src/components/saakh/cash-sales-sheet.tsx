"use client"

import { useActionState, useState } from "react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { recordCashSales, type ActionResult } from "@/lib/actions"
import { useI18n } from "@/i18n/client"

/** Optional cash-sales entry so the P&L isn't understated (Phased build plan, "P&L accuracy"). */
export function CashSalesSheet() {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const [, formAction, pending] = useActionState<ActionResult | null, FormData>(async (prev, formData) => {
    const result = await recordCashSales(prev, formData)
    if (result.ok) {
      toast.success(t("money.pnl.cashSaved"))
      setOpen(false)
    } else {
      toast.error(result.error === "invalid" ? t("errors.invalid") : t("errors.action"))
    }
    return result
  }, null)

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="outline" className="self-start">
          {t("money.pnl.cashAdd")}
        </Button>
      </SheetTrigger>
      <SheetContent side="bottom" closeLabel={t("common.close")}>
        <SheetHeader>
          <SheetTitle className="text-h2 text-primary">{t("money.pnl.cashTitle")}</SheetTitle>
          <SheetDescription>{t("money.pnl.cashHint")}</SheetDescription>
        </SheetHeader>
        <form action={formAction} className="flex flex-col gap-4 px-4 pb-6">
          <Field>
            <FieldLabel htmlFor="cash-sales">{t("money.pnl.cashLabel")}</FieldLabel>
            <Input id="cash-sales" name="amount" type="number" inputMode="numeric" min={0} step={1} required className="tabular" />
            <FieldDescription>{t("money.pnl.source")}</FieldDescription>
          </Field>
          <Button type="submit" size="lg" disabled={pending} aria-busy={pending || undefined}>
            {t("common.save")}
          </Button>
        </form>
      </SheetContent>
    </Sheet>
  )
}
