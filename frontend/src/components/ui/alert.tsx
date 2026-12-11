import { cn } from "@/lib/utils";

export function ErrorMessage({
  children,
  onRetry,
  className,
}: {
  children: React.ReactNode;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "border-destructive/30 text-destructive flex items-center justify-between gap-3 rounded-md border px-4 py-3 text-[15px]",
        className,
      )}
    >
      <span>{children}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="font-medium underline">
          Try again
        </button>
      )}
    </div>
  );
}
