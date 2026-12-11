"use client";

import { Popover as P } from "radix-ui";

import { cn } from "@/lib/utils";

export const Popover = P.Root;
export const PopoverTrigger = P.Trigger;

export function PopoverContent({
  className,
  align = "start",
  sideOffset = 6,
  ...props
}: React.ComponentProps<typeof P.Content>) {
  return (
    <P.Portal>
      <P.Content
        align={align}
        sideOffset={sideOffset}
        className={cn(
          "bg-background z-50 w-72 rounded-lg border p-4 shadow-md outline-none",
          className,
        )}
        {...props}
      />
    </P.Portal>
  );
}
