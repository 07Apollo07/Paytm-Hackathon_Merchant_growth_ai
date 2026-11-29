"use client"
// Saakh edits (DESIGN.md §2, §5): light theme only (no next-themes; the merchant app has no
// dark mode). Toasts are short and never the only record of a money event.

import { Toaster as Sonner, type ToasterProps } from "sonner"
import { CircleCheckIcon, InfoIcon, TriangleAlertIcon, OctagonXIcon, Loader2Icon } from "lucide-react"

const Toaster = ({ ...props }: ToasterProps) => {
  return (
    <Sonner
      theme="light"
      position="top-center"
      className="toaster group"
      icons={{
        success: <CircleCheckIcon aria-hidden="true" className="size-4 text-saakh-success" />,
        info: <InfoIcon aria-hidden="true" className="size-4 text-saakh-link" />,
        warning: <TriangleAlertIcon aria-hidden="true" className="size-4 text-saakh-warning" />,
        error: <OctagonXIcon aria-hidden="true" className="size-4 text-saakh-danger" />,
        loading: <Loader2Icon aria-hidden="true" className="size-4 animate-spin motion-reduce:animate-none" />,
      }}
      style={
        {
          "--normal-bg": "var(--popover)",
          "--normal-text": "var(--popover-foreground)",
          "--normal-border": "var(--border)",
          "--border-radius": "var(--radius)",
        } as React.CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
