"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { TopNav } from "@/components/layout/top-nav";
import { Skeleton } from "@/components/ui/skeleton";
import { initials } from "@/lib/format";
import { onboardingPath, useMe } from "@/lib/hooks/use-me";

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const me = useMe();
  const needsOnboarding = me.data && me.data.onboarding_step !== "done";

  useEffect(() => {
    if (me.data && me.data.onboarding_step !== "done") router.replace(onboardingPath(me.data));
  }, [me.data, router]);

  return (
    <>
      <TopNav initials={initials(me.data?.name, me.data?.email)} email={me.data?.email} />
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8">
        {me.isPending || needsOnboarding ? (
          <div aria-busy="true" aria-label="Loading" className="flex flex-col gap-4">
            <Skeleton className="h-8 w-64" />
            <Skeleton className="h-32 w-full" />
          </div>
        ) : (
          children
        )}
      </main>
    </>
  );
}
