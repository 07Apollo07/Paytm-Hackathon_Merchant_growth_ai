"use client"

import { useSyncExternalStore } from "react"

const noop = () => () => {}

/** False during SSR and hydration, true afterwards. No setState-in-effect, no mismatch. */
export function useHydrated() {
  return useSyncExternalStore(
    noop,
    () => true,
    () => false
  )
}

/** Reads a browser capability without an effect. `serverValue` is used for SSR + hydration. */
export function useBrowserValue<T>(read: () => T, serverValue: T) {
  return useSyncExternalStore(noop, read, () => serverValue)
}
