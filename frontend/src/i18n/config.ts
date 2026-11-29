export const locales = ["en", "mr", "hi", "kn", "ta"] as const
export type Locale = (typeof locales)[number]

export const defaultLocale: Locale = "en"
export const LOCALE_COOKIE = "NEXT_LOCALE"

export const isLocale = (value: unknown): value is Locale =>
  typeof value === "string" && (locales as readonly string[]).includes(value)

/**
 * BCP 47 tag for Intl formatters. `-u-nu-latn` forces Western digits in every language
 * (DESIGN.md §3); Marathi would otherwise default to Devanagari digits.
 */
export const intlLocale = (locale: Locale) => `${locale}-IN-u-nu-latn`
