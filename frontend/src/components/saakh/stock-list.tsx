import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import { getI18n } from "@/i18n/server"
import type { StockItemView } from "@/types/api"

/** Items, quantity on hand, low-stock badges, low stock first (DESIGN.md §5, §11). */
export async function StockList({ items }: { items: StockItemView[] }) {
  const { t } = await getI18n()
  return (
    <section aria-labelledby="stock-list-heading" className="rounded-lg border bg-card shadow-card">
      <h2 id="stock-list-heading" className="px-4 pt-4 pb-2 text-h2 text-primary">
        {t("stock.listTitle")}
      </h2>
      <ul className="divide-y">
        {items.map((item) => (
          <li
            key={item.id}
            className={cn("flex items-center justify-between gap-3 px-4 py-3", item.changed && "animate-changed")}
          >
            <div className="min-w-0">
              <p className="truncate font-medium text-primary">{item.name}</p>
              <p className="text-small text-muted-foreground">
                {item.changed ? (
                  <span className="font-medium text-saakh-link">{t("stock.changed")}</span>
                ) : (
                  t("stock.reorderAt", { level: item.reorderLevel })
                )}
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-3">
              <span className="tabular text-h2 font-bold text-primary">
                <span className="sr-only">{t("stock.onHand")}: </span>
                {item.qtyOnHand}
              </span>
              <Badge variant={item.lowStock ? "warning" : "success"} className="min-w-20">
                {item.lowStock ? t("stock.low") : t("stock.ok")}
              </Badge>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
