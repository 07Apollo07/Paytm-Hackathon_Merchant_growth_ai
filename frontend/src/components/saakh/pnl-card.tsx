import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { CashSalesSheet } from "@/components/saakh/cash-sales-sheet"
import { formatDate, formatINR } from "@/lib/format"
import { getI18n } from "@/i18n/server"
import type { PnlView } from "@/types/api"

/**
 * Profit and loss, labelled "From your Paytm sales and bills" because Paytm can't see cash
 * (CLAUDE.md product rules). Offers an optional cash-sales entry.
 */
export async function PnlCard({ pnl }: { pnl: PnlView }) {
  const { t, locale } = await getI18n()
  const tiles = [
    { key: "in", value: pnl.revenueIn },
    { key: "out", value: pnl.costOut },
    { key: "stock", value: pnl.stockValue },
  ] as const
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("money.pnl.title")}</CardTitle>
        <CardDescription>
          {t("money.pnl.source")} · {t("money.pnl.period", { from: formatDate(pnl.fromDate, locale), to: formatDate(pnl.toDate, locale) })}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <dl className="grid grid-cols-3 gap-2">
          {tiles.map((tile) => (
            <div key={tile.key} className="rounded-lg bg-muted p-3">
              <dt className="text-caption text-muted-foreground">{t(`money.pnl.${tile.key}`)}</dt>
              <dd className="tabular mt-1 text-body font-bold text-primary">{formatINR(tile.value)}</dd>
            </div>
          ))}
        </dl>
        {pnl.cashSalesIncluded !== null && (
          <p className="text-small text-muted-foreground">
            {t("money.pnl.cashIncluded", { amount: formatINR(pnl.cashSalesIncluded) })}
          </p>
        )}
        <div>
          <h3 className="text-small font-semibold text-muted-foreground">{t("money.pnl.categories")}</h3>
          <ul className="mt-1 divide-y">
            {pnl.categories.map((c) => (
              <li key={c.category} className="flex items-center justify-between gap-3 py-2">
                <span>{c.category}</span>
                <span className="tabular text-small text-muted-foreground">
                  {formatINR(c.revenue)} · {t("money.pnl.margin", { pct: c.marginPct })}
                </span>
              </li>
            ))}
          </ul>
        </div>
        <CashSalesSheet />
      </CardContent>
    </Card>
  )
}
