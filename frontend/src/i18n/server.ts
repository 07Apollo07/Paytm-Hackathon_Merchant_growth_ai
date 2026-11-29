import "server-only"

import { cache } from "react"
import { lang } from "next/root-params"
import en from "../../i18n/en.json"
import { defaultLocale, isLocale, type Locale } from "./config"
import { createTranslator, type Messages } from "./translate"

const loaders: Record<Locale, () => Promise<unknown>> = {
  en: async () => en,
  mr: () => import("../../i18n/mr.json").then((m) => m.default),
  hi: () => import("../../i18n/hi.json").then((m) => m.default),
  kn: () => import("../../i18n/kn.json").then((m) => m.default),
  ta: () => import("../../i18n/ta.json").then((m) => m.default),
}

/** Deep-merge a partial translation over English, so a missing key falls back to English. */
function merge(base: unknown, override: unknown): unknown {
  if (typeof base !== "object" || base === null || typeof override !== "object" || override === null) {
    return typeof override === "string" ? override : base
  }
  const out: Record<string, unknown> = { ...(base as Record<string, unknown>) }
  for (const [key, value] of Object.entries(override as Record<string, unknown>)) {
    out[key] = merge((base as Record<string, unknown>)[key], value)
  }
  return out
}

export async function getMessages(locale: Locale): Promise<Messages> {
  if (locale === "en") return en
  return merge(en, await loaders[locale]()) as Messages
}

/** Current locale from the `[lang]` root segment. */
export async function getLocale(): Promise<Locale> {
  const value = await lang()
  return isLocale(value) ? value : defaultLocale
}

/** For Server Components: `const { t, locale } = await getI18n()`. */
export const getI18n = cache(async () => {
  const locale = await getLocale()
  const messages = await getMessages(locale)
  return { locale, messages, t: createTranslator(messages, locale) }
})
