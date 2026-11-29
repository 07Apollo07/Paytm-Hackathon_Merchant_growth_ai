import Link from "next/link"
import { ChevronLeftIcon } from "lucide-react"
import { getI18n } from "@/i18n/server"

/** Title bar for every screen except Home: back link + H1 (DESIGN.md §3, §11). */
export async function PageHeader({
  title,
  backHref,
  action,
}: {
  title: string
  /** Path under /{lang}, e.g. "/app/money". Omit on top-level tabs. */
  backHref?: string
  action?: React.ReactNode
}) {
  const { t, locale } = await getI18n()
  return (
    <header className="sticky top-0 z-30 border-b bg-card">
      <div className="flex h-14 items-center gap-1 px-2">
        {backHref ? (
          <Link
            href={`/${locale}${backHref}`}
            className="inline-flex size-11 items-center justify-center rounded-lg text-primary hover:bg-muted"
          >
            <ChevronLeftIcon aria-hidden="true" className="size-6" />
            <span className="sr-only">{t("common.back")}</span>
          </Link>
        ) : (
          <span className="w-2" aria-hidden="true" />
        )}
        <h1 id="content" tabIndex={-1} className="flex-1 truncate text-h1 text-primary outline-none">
          {title}
        </h1>
        {action}
      </div>
    </header>
  )
}
