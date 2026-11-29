import { NextResponse, type NextRequest } from "next/server"
import { defaultLocale, isLocale, LOCALE_COOKIE, type Locale } from "@/i18n/config"

/**
 * Adds the language prefix: /app → /mr/app. Picks the NEXT_LOCALE cookie first, then
 * Accept-Language, then English. Lightweight on purpose: no data fetching here.
 */
function pickLocale(request: NextRequest): Locale {
  const fromCookie = request.cookies.get(LOCALE_COOKIE)?.value
  if (isLocale(fromCookie)) return fromCookie
  const header = request.headers.get("accept-language") ?? ""
  for (const part of header.split(",")) {
    const base = part.split(";")[0]?.trim().toLowerCase().split("-")[0]
    if (isLocale(base)) return base
  }
  return defaultLocale
}

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl
  const first = pathname.split("/")[1]
  if (isLocale(first)) return

  const locale = pickLocale(request)
  const url = request.nextUrl.clone()
  url.pathname = pathname === "/" ? `/${locale}/app` : `/${locale}${pathname}`
  return NextResponse.redirect(url)
}

export const config = {
  // Skip Next internals, API routes and any file with an extension (icons, manifest, fonts).
  matcher: ["/((?!_next|api|.*\\..*).*)"],
}
