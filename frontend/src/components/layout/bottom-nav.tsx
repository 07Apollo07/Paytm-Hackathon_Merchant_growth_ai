"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { HomeIcon, PackageIcon, NotebookPenIcon, WalletIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { useI18n } from "@/i18n/client"

const TABS = [
  { key: "home", href: "", Icon: HomeIcon },
  { key: "stock", href: "/stock", Icon: PackageIcon },
  { key: "khata", href: "/khata", Icon: NotebookPenIcon },
  { key: "money", href: "/money", Icon: WalletIcon },
] as const

/** Four tabs: Home, Stock, Khata, Money (DESIGN.md §4). */
export function BottomNav() {
  const { t, locale } = useI18n()
  const pathname = usePathname()
  const base = `/${locale}/app`

  return (
    <nav
      aria-label={t("nav.label")}
      className="fixed inset-x-0 bottom-0 z-40 border-t bg-card pb-[env(safe-area-inset-bottom)]"
    >
      <ul className="mx-auto grid max-w-120 grid-cols-4">
        {TABS.map(({ key, href, Icon }) => {
          const target = `${base}${href}`
          const active = href === "" ? pathname === base : pathname.startsWith(target)
          return (
            <li key={key}>
              <Link
                href={target}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative flex h-16 flex-col items-center justify-center gap-1 text-small font-medium",
                  active ? "text-saakh-link" : "text-muted-foreground hover:text-primary"
                )}
              >
                {active && (
                  <span aria-hidden="true" className="absolute inset-x-6 top-0 h-1 rounded-b-full bg-accent" />
                )}
                <Icon aria-hidden="true" className="size-5" strokeWidth={active ? 2.4 : 2} />
                {t(`nav.${key}`)}
              </Link>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
