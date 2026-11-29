"use client"

import Image from "next/image"
import { useState } from "react"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { StickyActionBar, StickyActionSpacer } from "@/components/layout/sticky-action-bar"
import { ActionButton } from "@/components/saakh/action-button"
import { DemoChip } from "@/components/saakh/demo-chip"
import { confirmBill } from "@/lib/actions"
import { formatDate, formatINR } from "@/lib/format"
import { cn } from "@/lib/utils"
import { useI18n } from "@/i18n/client"
import type { BillReviewView, DataSource } from "@/types/api"

/**
 * Bill photo → extracted lines to confirm, with price-rise and missed-scheme flags
 * (DESIGN.md §5). Unclear lines are highlighted. Nothing saves until "Confirm".
 */
export function BillReview({ bill, source }: { bill: BillReviewView; source: DataSource }) {
  const { t, locale } = useI18n()
  const [editing, setEditing] = useState(false)
  const [qty, setQty] = useState<Record<string, number>>(() =>
    Object.fromEntries(bill.lines.map((l) => [l.id, l.qty ?? 0]))
  )

  return (
    <>
      <div className="flex flex-col gap-3 px-4 pt-4">
        <Card>
          <CardContent className="flex gap-4">
            {bill.photoUrl ? (
              <Image
                src={bill.photoUrl}
                alt={t("bill.photoAlt", { distributor: bill.distributor })}
                width={80}
                height={96}
                unoptimized
                className="h-24 w-20 shrink-0 rounded-lg object-cover"
              />
            ) : (
              <div className="flex h-24 w-20 shrink-0 items-center justify-center rounded-lg bg-muted text-center text-caption text-muted-foreground">
                {t("bill.noPhoto")}
              </div>
            )}
            <div className="min-w-0">
              <h2 className="flex items-center gap-2 text-h2 text-primary">
                {bill.distributor} <DemoChip source={source} />
              </h2>
              <p className="text-small text-muted-foreground">
                {t("bill.dated", { date: formatDate(bill.billDate, locale), count: bill.lines.length })}
              </p>
              <p className="text-small text-muted-foreground">{t("bill.check")}</p>
            </div>
          </CardContent>
        </Card>

        {bill.flags.map((flag) => (
          <p
            key={flag.kind}
            className="rounded-lg border border-saakh-warning/30 bg-saakh-warning/8 p-4 text-body"
          >
            {flag.kind === "price_rise" ? (
              <>
                <strong className="text-saakh-warning">{t("bill.priceRise")}</strong>{" "}
                {t("bill.priceRiseBody", { item: flag.item, amount: formatINR(flag.deltaPerUnit), unit: flag.unit })}
              </>
            ) : (
              <>
                <strong className="text-saakh-warning">{t("bill.missedScheme")}</strong>{" "}
                {t("bill.missedSchemeBody", { item: flag.item, scheme: flag.scheme, qty: flag.missingQty })}
              </>
            )}
          </p>
        ))}

        <section aria-labelledby="bill-lines" className="overflow-hidden rounded-lg border bg-card shadow-card">
          <h2 id="bill-lines" className="sr-only">
            {t("bill.linesTitle")}
          </h2>
          <ul className="divide-y">
            {bill.lines.map((line) => (
              <li
                key={line.id}
                className={cn(
                  "flex min-h-14 items-center justify-between gap-3 px-4 py-3",
                  line.unclear && "bg-saakh-warning/8"
                )}
              >
                <div className="min-w-0">
                  <p className="text-primary">{line.name}</p>
                  {line.unclear && (
                    <p className="text-small font-semibold text-saakh-warning">{t("bill.unclear")}</p>
                  )}
                </div>
                {editing ? (
                  <div className="flex items-center gap-2">
                    <label htmlFor={`qty-${line.id}`} className="sr-only">
                      {t("bill.qtyLabel", { item: line.name })}
                    </label>
                    <Input
                      id={`qty-${line.id}`}
                      type="number"
                      inputMode="numeric"
                      min={0}
                      max={10000}
                      step={1}
                      className="tabular w-20 text-right"
                      value={qty[line.id]}
                      onChange={(e) => setQty((q) => ({ ...q, [line.id]: Math.max(0, Math.trunc(Number(e.target.value) || 0)) }))}
                    />
                    <span className="tabular text-small text-muted-foreground">
                      × {line.unitCost === null ? "—" : formatINR(line.unitCost)}
                    </span>
                  </div>
                ) : (
                  <span className="tabular shrink-0 text-primary">
                    {t("bill.lineCost", {
                      qty: `${qty[line.id]}${line.unclear ? "?" : ""}`,
                      cost: line.unitCost === null ? "—" : formatINR(line.unitCost),
                    })}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </section>
        <StickyActionSpacer />
      </div>

      <StickyActionBar>
        <Button variant="outline" size="lg" className="flex-1" onClick={() => setEditing((e) => !e)} aria-pressed={editing}>
          {editing ? t("common.done") : t("common.edit")}
        </Button>
        <ActionButton
          size="lg"
          className="flex-[2]"
          action={() => confirmBill(bill.billId, qty)}
          successMessage={t("bill.confirmed")}
        >
          {t("bill.confirm")}
        </ActionButton>
      </StickyActionBar>
    </>
  )
}
