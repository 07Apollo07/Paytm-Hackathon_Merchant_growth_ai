"use client"

import { useEffect } from "react"
import { ErrorState } from "@/components/saakh/error-state"
import { useI18n } from "@/i18n/client"

/** Route-level error boundary for the merchant app. The demo must never show a stack trace. */
export default function MerchantError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const { t } = useI18n()
  useEffect(() => {
    console.error(error)
  }, [error])
  return (
    <main id="content" className="pt-6">
      <ErrorState message={t("errors.generic")} reset={reset} />
    </main>
  )
}
