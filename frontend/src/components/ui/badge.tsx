import { cn } from "@/lib/utils";

export function Badge({
  className,
  tone = "neutral",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: "neutral" | "fit" | "gap" | "outline" }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[13px]",
        tone === "neutral" && "bg-muted text-foreground",
        tone === "outline" && "text-muted-foreground border",
        tone === "fit" && "bg-fit-muted text-fit",
        tone === "gap" && "bg-gap-muted text-gap",
        className,
      )}
      {...props}
    />
  );
}
