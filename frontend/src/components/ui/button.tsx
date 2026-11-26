import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const variants = cva("button btn", {
  variants: { variant: { primary: "button-primary btn-primary", secondary: "button-secondary btn-outline", ghost: "button-ghost btn-ghost", danger: "button-danger btn-error" },
              size: { default: "", small: "button-small btn-sm", icon: "button-icon btn-square" } },
  defaultVariants: { variant: "primary", size: "default" },
});

export function Button({ className, variant, size, asChild, ...props }: React.ComponentProps<"button"> & VariantProps<typeof variants> & { asChild?: boolean }) {
  const Component = asChild ? Slot : "button";
  return <Component className={cn(variants({ variant, size }), className)} {...props}/>;
}
