import { BottomNav } from "@/components/layout/bottom-nav"

/** Home, Stock, Khata and Money share the bottom tab bar. */
export default function TabsLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <main className="pb-24">{children}</main>
      <BottomNav />
    </>
  )
}
