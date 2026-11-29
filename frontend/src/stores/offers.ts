"use client"

import { create } from "zustand"

/**
 * Offer hand-off flow (DESIGN.md §7): idle → viewing → handed_off.
 * Offer data itself is read-only and comes from the server as props; this store holds
 * only which offer is open and where the hand-off stands. No optimistic updates.
 */
type HandoffStatus = "idle" | "viewing" | "handed_off"

interface OffersState {
  selectedOfferId: string | null
  handoffStatus: HandoffStatus
  viewOffer: (offerId: string) => void
  markHandedOff: () => void
  reset: () => void
}

export const useOffersStore = create<OffersState>()((set) => ({
  selectedOfferId: null,
  handoffStatus: "idle",
  viewOffer: (offerId) => set({ selectedOfferId: offerId, handoffStatus: "viewing" }),
  markHandedOff: () => set({ handoffStatus: "handed_off" }),
  reset: () => set({ selectedOfferId: null, handoffStatus: "idle" }),
}))
