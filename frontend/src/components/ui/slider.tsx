"use client";

import { Slider as S } from "radix-ui";

import { cn } from "@/lib/utils";

export function Slider({ className, ...props }: React.ComponentProps<typeof S.Root>) {
  return (
    <S.Root
      className={cn("relative flex h-11 w-full touch-none items-center select-none", className)}
      {...props}
    >
      <S.Track className="bg-muted relative h-1.5 w-full grow overflow-hidden rounded-full">
        <S.Range className="bg-primary absolute h-full" />
      </S.Track>
      <S.Thumb
        aria-label={props["aria-label"]}
        className="border-primary bg-background focus-visible:ring-ring block size-5 rounded-full border-2 focus-visible:ring-2 focus-visible:outline-none"
      />
    </S.Root>
  );
}
