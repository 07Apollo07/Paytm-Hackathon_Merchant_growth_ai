"use client"

import { useEffect, useRef, useState } from "react"
import { useBrowserValue } from "@/hooks/use-hydrated"
import { useI18n } from "@/i18n/client"

/** One sighting = one unit: the camera sees the same code many times a second. */
const SAME_CODE_PAUSE_MS = 1500

/**
 * Rear-camera barcode scanner (ZXing). Formats: UPC-A/E, EAN-13/8, Code 128/39/93, Codabar, ITF,
 * QR, Data Matrix, Aztec, PDF417. getUserMedia needs HTTPS or localhost; elsewhere (or if
 * permission is denied) it says so and the typed / pick-from-stock entry below takes over.
 */
export function BarcodeScanner({ onCode }: { onCode: (code: string) => void }) {
  const { t } = useI18n()
  const video = useRef<HTMLVideoElement>(null)
  const onCodeRef = useRef(onCode)
  // getUserMedia only exists on HTTPS/localhost; assume it on the server render to avoid a layout jump.
  const supported = useBrowserValue(() => Boolean(navigator.mediaDevices?.getUserMedia), true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    onCodeRef.current = onCode
  }, [onCode])

  useEffect(() => {
    if (!supported) return
    let stopped = false
    let controls: { stop: () => void } | undefined
    const last = { code: "", at: 0 }

    void (async () => {
      const [{ BrowserMultiFormatReader }, { BarcodeFormat, DecodeHintType }] = await Promise.all([
        import("@zxing/browser"),
        import("@zxing/library"),
      ])
      // Few formats + TRY_HARDER: every extra format costs decode time per frame, and the rare 1D
      // formats (ITF, Codabar) cause misreads. Shop packs are EAN/UPC; the demo sheet is Code 128 + QR.
      const hints = new Map<number, unknown>([
        [DecodeHintType.POSSIBLE_FORMATS, [
          BarcodeFormat.EAN_13, BarcodeFormat.EAN_8, BarcodeFormat.UPC_A, BarcodeFormat.UPC_E,
          BarcodeFormat.CODE_128, BarcodeFormat.QR_CODE,
        ]],
        [DecodeHintType.TRY_HARDER, true],
      ])
      try {
        const reader = new BrowserMultiFormatReader(hints, { delayBetweenScanAttempts: 150 })
        // The browser default is often 640x480, too coarse for thin bars; ask for HD.
        const c = await reader.decodeFromConstraints(
          { video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } } },
          video.current ?? undefined,
          (result) => {
            if (!result) return
            const code = result.getText()
            const now = Date.now()
            if (code === last.code && now - last.at < SAME_CODE_PAUSE_MS) return
            last.code = code
            last.at = now
            onCodeRef.current(code)
          }
        )
        if (stopped) c.stop()
        else controls = c
      } catch {
        if (!stopped) setFailed(true) // permission denied or no camera
      }
    })()

    return () => {
      stopped = true
      controls?.stop()
    }
  }, [supported])

  if (!supported || failed) {
    return (
      <p role="status" className="rounded-lg border bg-card p-4 text-small text-saakh-warning">
        {t("checkout.cameraUnavailable")}
      </p>
    )
  }
  return (
    <div className="overflow-hidden rounded-lg border bg-black">
      <video ref={video} className="aspect-[4/3] w-full object-cover" muted playsInline aria-label={t("checkout.scanHint")} />
      <p className="bg-card px-4 py-2 text-small text-muted-foreground">{t("checkout.scanHint")}</p>
    </div>
  )
}
