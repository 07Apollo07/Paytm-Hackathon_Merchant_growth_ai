import { getI18n } from "@/i18n/server"

/** Merchant app frame: single column, max 480px (DESIGN.md §4). */
export default async function MerchantLayout({ children }: LayoutProps<"/[lang]/app">) {
  const { t } = await getI18n()
  return (
    <>
      <a
        href="#content"
        className="sr-only z-50 rounded-lg bg-primary px-4 py-3 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        {t("common.skipToContent")}
      </a>
      <div className="mx-auto min-h-dvh w-full max-w-120 bg-background">{children}</div>
    </>
  )
}
