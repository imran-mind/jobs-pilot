"use client";

import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const STEPS = [
  { href: "/onboarding/upload", label: "Upload" },
  { href: "/onboarding/profile", label: "Review profile" },
  { href: "/onboarding/preferences", label: "Preferences" },
] as const;

export function OnboardingSteps() {
  const pathname = usePathname();
  const current = STEPS.findIndex((s) => pathname.startsWith(s.href));
  return (
    <ol aria-label="Onboarding progress" className="flex items-center gap-4 text-[13px]">
      {STEPS.map((step, i) => (
        <li
          key={step.href}
          aria-current={i === current ? "step" : undefined}
          className={cn(
            "flex items-center gap-2",
            i === current ? "text-foreground font-medium" : "text-muted-foreground",
          )}
        >
          <span
            className={cn(
              "flex size-6 items-center justify-center rounded-full border text-[12px]",
              i <= current && "border-foreground",
              i < current && "bg-foreground text-background",
            )}
          >
            {i + 1}
          </span>
          {step.label}
        </li>
      ))}
    </ol>
  );
}
