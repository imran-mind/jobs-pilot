"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

export const NAV_LINKS = [
  { href: "/matches", label: "Matches" },
  { href: "/profile", label: "Profile" },
  { href: "/digests", label: "Digest" },
  { href: "/settings", label: "Settings" },
] as const;

export function TopNav({ initials }: { initials: string }) {
  const pathname = usePathname();
  return (
    <header className="border-b">
      <nav
        aria-label="Main"
        className="mx-auto flex h-14 max-w-5xl items-center gap-1 overflow-x-auto px-4 sm:gap-4"
      >
        <Link href="/matches" className="mr-2 font-semibold tracking-tight sm:mr-6">
          JobPilot
        </Link>
        <ul className="flex flex-1 items-center gap-1 sm:gap-2">
          {NAV_LINKS.map((link) => {
            const active = pathname === link.href || pathname.startsWith(`${link.href}/`);
            return (
              <li key={link.href}>
                <Link
                  href={link.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "text-muted-foreground hover:text-foreground inline-flex h-11 items-center rounded-md px-2 text-[15px] sm:px-3",
                    active && "text-foreground font-medium",
                  )}
                >
                  {link.label}
                </Link>
              </li>
            );
          })}
        </ul>
        <span
          aria-label="Your account"
          role="img"
          className="bg-muted flex size-9 shrink-0 items-center justify-center rounded-full text-[13px] font-medium"
        >
          {initials}
        </span>
      </nav>
    </header>
  );
}
