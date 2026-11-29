// Saakh edits (DESIGN.md §2, §5): status variants (success / warning / danger / info).
// A badge always carries a word ("On track", "Needs attention"); colour never carries meaning alone.
// Text is the full-strength token on a 10% tint of the same token, so contrast stays ≥ 4.5:1.
import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "cn"
import { Slot } from "radix-ui"

const badgeVariants = cva(
  "group/badge inline-flex h-6 w-fit shrink-0 items-center justify-center gap-1 overflow-hidden rounded-full border border-transparent px-2.5 text-caption font-medium whitespace-nowrap [&>svg]:pointer-events-none [&>svg]:size-3.5!",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground",
        secondary: "bg-secondary text-secondary-foreground",
        outline: "border-border bg-card text-muted-foreground",
        success: "bg-saakh-success/10 text-saakh-success",
        warning: "bg-saakh-warning/10 text-saakh-warning",
        danger: "bg-saakh-danger/10 text-saakh-danger",
        info: "bg-secondary text-saakh-link",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
)

function Badge({
  className,
  variant = "default",
  asChild = false,
  ...props
}: React.ComponentProps<"span"> &
  VariantProps<typeof badgeVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot.Root : "span"

  return (
    <Comp
      data-slot="badge"
      data-variant={variant}
      className={cn(badgeVariants({ variant }), className)}
      {...props}
    />
  )
}

export { Badge, badgeVariants }
