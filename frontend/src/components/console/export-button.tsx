"use client"

import { DownloadIcon } from "lucide-react"
import { Button } from "@/components/ui/button"

/** Downloads the segment table as CSV. Read-only export; nothing leaves the browser. */
export function ExportButton({ label, rows, filename }: { label: string; rows: string[][]; filename: string }) {
  function download() {
    const csv = rows.map((r) => r.map((cell) => `"${cell.replaceAll('"', '""')}"`).join(",")).join("\n")
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }))
    const a = Object.assign(document.createElement("a"), { href: url, download: filename })
    a.click()
    URL.revokeObjectURL(url)
  }
  return (
    <Button variant="accent" size="sm" onClick={download}>
      <DownloadIcon aria-hidden="true" />
      {label}
    </Button>
  )
}
