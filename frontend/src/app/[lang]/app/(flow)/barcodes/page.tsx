import type { Metadata } from "next"
import { Suspense } from "react"
import { toSVG } from "bwip-js/node"
import { PageHeader } from "@/components/layout/page-header"
import { ErrorState } from "@/components/saakh/error-state"
import { Skeleton } from "@/components/ui/skeleton"
import { getStock } from "@/lib/api/queries"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("barcodes.title") }
}

/**
 * Demo barcode sheet: the shop's seeded barcodes, to scan on the Checkout screen from a second
 * screen or paper. Printed as Code 128, not EAN-13: the seed's 13-digit codes fail the EAN-13
 * check digit, so EAN-13 renderers and scanners reject them. Each code also gets a QR of the same
 * text, which webcams read from a screen far more reliably than thin 1D bars.
 */
export default async function BarcodesPage() {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("barcodes.title")} backHref="/app/stock" />
      <div className="px-4 pt-4 pb-8">
        <p className="text-small text-muted-foreground">{t("barcodes.hint")}</p>
        <Suspense fallback={<Skeleton className="mt-3 h-96 w-full rounded-lg" />}>
          <Sheet />
        </Suspense>
      </div>
    </>
  )
}

/** Wide bars plus a quiet zone: thin, edge-to-edge bars are what webcams fail to read. */
function barcodeUrl(code: string): string {
  const svg = toSVG({ bcid: "code128", text: code, includetext: true, scale: 3, height: 18, paddingwidth: 12 })
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`
}

/** The same code as a QR: reads far more reliably from a phone or laptop screen. */
function qrUrl(code: string): string {
  const svg = toSVG({ bcid: "qrcode", text: code, scale: 4, paddingwidth: 4, paddingheight: 4 })
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`
}

async function Sheet() {
  const [res, { t }] = await Promise.all([getStock(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const items = res.data.items.filter((i) => i.barcode)
  if (items.length === 0) return <p className="mt-3">{t("barcodes.none")}</p>
  return (
    <ul className="mt-3 flex flex-col gap-3 print:grid print:grid-cols-2">
      {items.map((i) => (
        <li key={i.id} className="break-inside-avoid rounded-lg border bg-white p-3 text-black">
          <div className="flex items-center gap-3">
            {/* eslint-disable-next-line @next/next/no-img-element -- generated SVG data URL, nothing to optimise */}
            <img src={barcodeUrl(i.barcode!)} alt={`${i.name} ${i.barcode}`} className="h-auto min-w-0 flex-1" />
            {/* eslint-disable-next-line @next/next/no-img-element -- generated SVG data URL, nothing to optimise */}
            <img src={qrUrl(i.barcode!)} alt="" className="size-24 shrink-0" />
          </div>
          <p className="mt-1 text-center text-small">{i.name}</p>
        </li>
      ))}
    </ul>
  )
}
