"use client"

import { create } from "zustand"

/**
 * The scanned checkout cart: barcodes and quantities only. Prices and the total always come from
 * the API (POST /cart/price); this store never holds or computes money.
 * `cartId` makes a checkout idempotent: the API answers 409 to a second sale with the same id.
 */
export interface CartLine {
  barcode: string
  qty: number
}

interface CartState {
  cartId: string
  lines: CartLine[]
  add: (barcode: string) => void
  setQty: (barcode: string, qty: number) => void
  remove: (barcode: string) => void
  clear: () => void
}

/** crypto.randomUUID only exists on HTTPS/localhost; the demo phone may be on plain http over LAN. */
function newCartId(): string {
  return globalThis.crypto?.randomUUID?.() ?? `cart-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

const MAX_QTY = 500

export const useCartStore = create<CartState>()((set) => ({
  cartId: newCartId(),
  lines: [],
  add: (barcode) =>
    set((s) => {
      const code = barcode.trim()
      if (!code) return s
      const hit = s.lines.find((l) => l.barcode === code)
      if (hit) {
        return { lines: s.lines.map((l) => (l === hit ? { ...l, qty: Math.min(MAX_QTY, l.qty + 1) } : l)) }
      }
      return { lines: [...s.lines, { barcode: code, qty: 1 }] }
    }),
  setQty: (barcode, qty) =>
    set((s) => ({
      lines: s.lines.map((l) => (l.barcode === barcode ? { ...l, qty: Math.max(1, Math.min(MAX_QTY, qty)) } : l)),
    })),
  remove: (barcode) => set((s) => ({ lines: s.lines.filter((l) => l.barcode !== barcode) })),
  clear: () => set({ lines: [], cartId: newCartId() }),
}))
