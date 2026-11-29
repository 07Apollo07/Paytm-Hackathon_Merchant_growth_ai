import type en from "../../i18n/en.json"
import { intlLocale, type Locale } from "./config"

export type Messages = typeof en

/** Dotted paths to string leaves of en.json, minus plural suffixes. */
type Leaves<T, P extends string = ""> = {
  [K in keyof T & string]: T[K] extends string
    ? `${P}${K extends `${infer Base}_${"one" | "other"}` ? Base : K}`
    : Leaves<T[K], `${P}${K}.`>
}[keyof T & string]

export type MessageKey = Leaves<Messages>
export type MessageVars = Record<string, string | number>
export type TFunction = (key: MessageKey, vars?: MessageVars) => string

function lookup(messages: unknown, path: string): unknown {
  return path.split(".").reduce<unknown>((node, part) => {
    return node && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined
  }, messages)
}

/**
 * Builds `t(key, vars)`. `{name}` placeholders are filled from vars. If vars has a numeric
 * `count`, `key_one` / `key_other` is picked with Intl.PluralRules. Missing keys return the
 * key itself so gaps are visible in review, never a crash.
 */
export function createTranslator(messages: Messages, locale: Locale): TFunction {
  const plural = new Intl.PluralRules(intlLocale(locale))
  return (key, vars) => {
    let template: unknown
    if (vars && typeof vars.count === "number") {
      template = lookup(messages, `${key}_${plural.select(vars.count)}`) ?? lookup(messages, `${key}_other`)
    }
    template ??= lookup(messages, key)
    if (typeof template !== "string") return key
    if (!vars) return template
    return template.replace(/\{(\w+)\}/g, (match, name: string) =>
      name in vars ? String(vars[name]) : match
    )
  }
}
