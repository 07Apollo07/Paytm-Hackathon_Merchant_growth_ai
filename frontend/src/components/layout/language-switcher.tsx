"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { CheckIcon } from "lucide-react"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { cn } from "@/lib/utils"
import { useI18n } from "@/i18n/client"
import { LOCALE_COOKIE, locales, type Locale } from "@/i18n/config"

function remember(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=31536000; samesite=lax`
}

/** Language chip in the header; opens a bottom sheet with the five languages. */
export function LanguageSwitcher({ className }: { className?: string }) {
  const { t, locale } = useI18n()
  const pathname = usePathname()
  const rest = pathname.split("/").slice(2).join("/")

  return (
    <Sheet>
      <SheetTrigger
        className={cn(
          "inline-flex h-11 items-center rounded-full bg-white/15 px-4 text-body font-semibold text-white hover:bg-white/25 focus-visible:outline-white",
          className
        )}
      >
        <span className="sr-only">{t("lang.choose")}: </span>
        {t(`lang.names.${locale}`)}
      </SheetTrigger>
      <SheetContent side="bottom" closeLabel={t("common.close")}>
        <SheetHeader>
          <SheetTitle className="text-h2 text-primary">{t("lang.choose")}</SheetTitle>
          <SheetDescription className="sr-only">{t("lang.label")}</SheetDescription>
        </SheetHeader>
        <ul className="flex flex-col gap-1 px-4 pb-6">
          {locales.map((l) => (
            <li key={l}>
              <Link
                href={`/${l}/${rest}`}
                lang={l}
                hrefLang={l}
                onClick={() => remember(l)}
                aria-current={l === locale ? "true" : undefined}
                className={cn(
                  "flex h-12 items-center justify-between rounded-lg px-3 text-body font-medium",
                  l === locale ? "bg-secondary text-primary" : "hover:bg-muted"
                )}
              >
                {t(`lang.names.${l}`)}
                {l === locale && <CheckIcon aria-hidden="true" className="size-5 text-saakh-link" />}
              </Link>
            </li>
          ))}
        </ul>
      </SheetContent>
    </Sheet>
  )
}
