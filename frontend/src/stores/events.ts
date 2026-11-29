"use client"

import { create } from "zustand"
import type { SoundboxEventView } from "@/types/api"

/**
 * Live Soundbox / WhatsApp events (DESIGN.md §7). Seeded from the server render, then
 * appended as events arrive. Keeps the last 50. Drives SoundboxDisplay.
 */
const MAX_EVENTS = 50

interface EventState {
  events: SoundboxEventView[]
  /** What the Soundbox is saying right now (on-screen text equivalent of the speech). */
  speaking: string | null
  seed: (events: SoundboxEventView[]) => void
  push: (event: SoundboxEventView) => void
  setSpeaking: (text: string | null) => void
}

export const useEventStore = create<EventState>()((set) => ({
  events: [],
  speaking: null,
  seed: (events) => set({ events: events.slice(0, MAX_EVENTS) }),
  push: (event) => set((s) => ({ events: [event, ...s.events].slice(0, MAX_EVENTS) })),
  setSpeaking: (speaking) => set({ speaking }),
}))
