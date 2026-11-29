import Link from "next/link"
import { ChevronRightIcon, UserRoundIcon } from "lucide-react"
import { LanguageSwitcher } from "@/components/layout/language-switcher"
import { SaakhArc } from "@/components/saakh/saakh-arc"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"
import { getI18n } from "@/i18n/server"
import type { ShopHeaderView } from "@/types/api"

/**
 * Home header: the one bold moment of the app. Paytm navy with the cyan Saakh arc rising
 * behind the shop name; everything below it stays quiet.
 */
export async function ShopHeader({ shop }: { shop: ShopHeaderView }) {
  const { t, locale } = await getI18n()
  const working = shop.device.state === "working"
  return (
    <header className="relative isolate overflow-hidden rounded-b-xl bg-primary px-4 pt-4 pb-6 text-primary-foreground">
      <SaakhArc className="absolute -right-24 -bottom-24 -z-10 w-64 opacity-90" strokeWidth={9} />
      <SaakhArc className="absolute -right-8 -bottom-24 -z-10 w-40 opacity-35" strokeWidth={9} />

      <div className="flex items-center justify-between gap-3">
        <p className="text-small font-semibold text-white/85">{t("common.appName")}</p>
        <div className="flex items-center gap-2">
          <LanguageSwitcher />
          <Link
            href={`/${locale}/app/profile`}
            className="inline-flex size-11 items-center justify-center rounded-full bg-white/15 text-white hover:bg-white/25 focus-visible:outline-white"
          >
            <UserRoundIcon aria-hidden="true" className="size-5" />
            <span className="sr-only">{t("profile.title")}</span>
          </Link>
        </div>
      </div>
      <p className="mt-3 text-body text-white/85">{t("header.greeting", { name: shop.displayName })}</p>
      <h1 id="content" tabIndex={-1} className="mt-0.5 text-h1 outline-none">
        {shop.shopName}
      </h1>
      <Link
        href={`/${locale}/app/device`}
        className="mt-2 -ml-1 inline-flex min-h-11 items-center gap-2 rounded-lg px-1 text-body text-white/85 hover:text-white"
      >
        <span
          aria-hidden="true"
          className={cn("size-2.5 rounded-full ring-2 ring-white/80", working ? "bg-saakh-success" : "bg-saakh-warning")}
        />
        <span>
          {t(`header.device.${shop.device.state}`)} · {t("header.location", { area: shop.area, city: shop.city })}
        </span>
        <span className="sr-only">, {t("header.deviceLink")}</span>
        <ChevronRightIcon aria-hidden="true" className="size-4" />
      </Link>
    </header>
  )
}

export function ShopHeaderSkeleton() {
  return (
    <div className="rounded-b-xl bg-primary px-4 pt-4 pb-6" aria-hidden="true">
      <Skeleton className="h-11 w-24 bg-white/20" />
      <Skeleton className="mt-3 h-5 w-40 bg-white/20" />
      <Skeleton className="mt-2 h-7 w-56 bg-white/20" />
      <Skeleton className="mt-4 h-5 w-64 bg-white/20" />
    </div>
  )
}
