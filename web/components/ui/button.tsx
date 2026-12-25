import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "@/lib/utils"
import { Slot } from "@radix-ui/react-slot"

const buttonVariants = cva(
  "group/button inline-flex shrink-0 items-center justify-center rounded-lg border border-transparent font-semibold whitespace-nowrap transition select-none active:not-aria-[haspopup]:scale-[.985] disabled:pointer-events-none disabled:opacity-50 aria-invalid:border-destructive [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default: "bg-(image:--go) text-white shadow-[0_8px_22px_#6d4bf63d,inset_0_1px_0_#ffffff55] hover:brightness-110",
        outline: "border-input bg-card text-foreground hover:border-primary hover:bg-muted aria-expanded:bg-muted",
        secondary: "bg-secondary text-foreground hover:bg-(--sf3)",
        ghost: "text-muted-foreground hover:bg-muted hover:text-foreground aria-expanded:bg-muted",
        destructive: "border-bad/40 bg-bad-soft text-bad hover:border-bad",
        link: "text-(--link) underline-offset-4 hover:underline",
      },
      size: {
        default: "h-11 gap-2 px-4 text-sm",
        xs: "h-8 gap-1 rounded-sm px-2.5 text-xs",
        sm: "h-9 gap-1.5 rounded-md px-3 text-[13px]",
        lg: "h-12 gap-2 px-5 text-[15px]",
        icon: "size-10",
        "icon-xs": "size-7 rounded-sm",
        "icon-sm": "size-9 rounded-md",
        "icon-lg": "size-11",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "default",
  size = "default",
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean
  }) {
  const Comp = asChild ? Slot : "button"

  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
