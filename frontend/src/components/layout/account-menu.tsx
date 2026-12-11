"use client";

import { DropdownMenu } from "radix-ui";

import { useSignOut } from "@/lib/hooks/use-me";

export function AccountMenu({ initials, email }: { initials: string; email?: string }) {
  const signOut = useSignOut();
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        aria-label="Account menu"
        className="focus-visible:ring-ring flex size-11 shrink-0 items-center justify-center rounded-full focus-visible:ring-2 focus-visible:outline-none"
      >
        <span className="bg-muted flex size-9 items-center justify-center rounded-full text-[13px] font-medium">
          {initials}
        </span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={6}
          className="bg-background z-50 min-w-48 rounded-md border p-1 shadow-md"
        >
          {email && (
            <DropdownMenu.Label className="text-muted-foreground px-2 py-1.5 text-[13px]">
              {email}
            </DropdownMenu.Label>
          )}
          <DropdownMenu.Item
            onSelect={() => signOut.mutate()}
            className="data-[highlighted]:bg-accent cursor-pointer rounded-sm px-2 py-2 text-[15px] outline-none"
          >
            Sign out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
