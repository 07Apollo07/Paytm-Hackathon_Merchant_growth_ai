"use client"

import { createContext, useContext, useMemo } from "react"
import type { Locale } from "./config"
import { createTranslator, type Messages, type TFunction } from "./translate"

type I18nContextValue = { locale: Locale; t: TFunction }

const I18nContext = createContext<I18nContextValue | null>(null)

export function I18nProvider({
  locale,
  messages,
  children,
}: {
  locale: Locale
  messages: Messages
  children: React.ReactNode
}) {
  const value = useMemo(() => ({ locale, t: createTranslator(messages, locale) }), [locale, messages])
  return <I18nContext value={value}>{children}</I18nContext>
}

/** For Client Components: `const { t, locale } = useI18n()`. */
export function useI18n(): I18nContextValue {
  const value = useContext(I18nContext)
  if (!value) throw new Error("useI18n must be used inside <I18nProvider>")
  return value
}
