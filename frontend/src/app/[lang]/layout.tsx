import type { Metadata, Viewport } from "next"
import { Inter, Noto_Sans_Devanagari, Noto_Sans_Kannada, Noto_Sans_Tamil } from "next/font/google"
import { notFound } from "next/navigation"
import { lang } from "next/root-params"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { I18nProvider } from "@/i18n/client"
import { isLocale, locales } from "@/i18n/config"
import { getI18n } from "@/i18n/server"
import "../globals.css"

// DESIGN.md §3: Inter for Latin, Noto Sans for Indic scripts. Self-hosted by next/font,
// display: swap. Indic faces aren't preloaded; unicode-range means a browser only downloads
// them when the page actually contains that script.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" })
const devanagari = Noto_Sans_Devanagari({
  subsets: ["devanagari"],
  weight: ["400", "600"],
  variable: "--font-devanagari",
  display: "swap",
  preload: false,
})
const kannada = Noto_Sans_Kannada({
  subsets: ["kannada"],
  weight: ["400", "600"],
  variable: "--font-kannada",
  display: "swap",
  preload: false,
})
const tamil = Noto_Sans_Tamil({
  subsets: ["tamil"],
  weight: ["400", "600"],
  variable: "--font-tamil",
  display: "swap",
  preload: false,
})

export function generateStaticParams() {
  return locales.map((lang) => ({ lang }))
}

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return {
    title: { default: t("meta.title"), template: `%s · ${t("meta.title")}` },
    description: t("meta.description"),
    applicationName: t("meta.title"),
    // Demo build: keep it out of search engines.
    robots: { index: false, follow: false },
  }
}

export const viewport: Viewport = {
  themeColor: "#002E6E",
  width: "device-width",
  initialScale: 1,
  // Never block pinch-zoom: text must work at 200% (DESIGN.md §3).
}

export default async function RootLayout({ children }: LayoutProps<"/[lang]">) {
  if (!isLocale(await lang())) notFound()
  const { locale, messages } = await getI18n()

  return (
    <html
      lang={locale}
      className={`${inter.variable} ${devanagari.variable} ${kannada.variable} ${tamil.variable}`}
    >
      <body className="min-h-dvh">
        <I18nProvider locale={locale} messages={messages}>
          <TooltipProvider>{children}</TooltipProvider>
          <Toaster />
        </I18nProvider>
      </body>
    </html>
  )
}
