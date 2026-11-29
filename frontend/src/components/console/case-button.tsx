"use client"

import { toast } from "sonner"
import { Button } from "@/components/ui/button"

/** Opens a support case. Case management is an API job (not built yet); this confirms the tap. */
export function CaseButton({ label, shopName, doneMessage }: { label: string; shopName: string; doneMessage: string }) {
  return (
    <Button variant="link" size="sm" className="mt-1" onClick={() => toast.info(`${doneMessage}: ${shopName}`)}>
      {label}
      <span className="sr-only">: {shopName}</span>
    </Button>
  )
}
