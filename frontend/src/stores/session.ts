"use client"

import { create } from "zustand"
import { persist } from "zustand/middleware"

/**
 * Session UI state (DESIGN.md §7). Language lives in the URL (/mr/app) and the
 * NEXT_LOCALE cookie so the server renders the right language; it isn't duplicated here.
 * Never persist amounts, account details or tokens.
 */
interface SessionState {
  /** Shows DemoChips. Data still comes from the server either way. */
  demoMode: boolean
  /** Count-up plays once per session on the Money tab (DESIGN.md §5 SaakhMeter). */
  meterAnimated: boolean
  setDemoMode: (on: boolean) => void
  markMeterAnimated: () => void
  reset: () => void
}

export const useSessionStore = create<SessionState>()(
  persist(
    (set) => ({
      demoMode: true,
      meterAnimated: false,
      setDemoMode: (demoMode) => set({ demoMode }),
      markMeterAnimated: () => set({ meterAnimated: true }),
      reset: () => set({ demoMode: true, meterAnimated: false }),
    }),
    {
      name: "saakh-session",
      // Only non-sensitive UI flags are persisted.
      partialize: (s) => ({ demoMode: s.demoMode }),
    }
  )
)
