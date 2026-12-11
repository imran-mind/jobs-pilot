"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { PreferencesScreen } from "@/components/preferences/preferences-screen";
import { usePreferences } from "@/lib/hooks/use-preferences";

/** Preferences opened from a Settings "Change" link; scrolls to the section in the hash. */
export function PreferencesSettings() {
  const router = useRouter();
  const loaded = usePreferences().isSuccess;
  useEffect(() => {
    if (!loaded || !window.location.hash) return;
    document.getElementById(window.location.hash.slice(1))?.scrollIntoView({ block: "start" });
  }, [loaded]);
  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-col gap-4">
      <Link
        href="/settings"
        className="text-muted-foreground hover:text-foreground inline-flex min-h-11 items-center gap-1 text-[15px]"
      >
        <ArrowLeft aria-hidden="true" className="size-4" /> Settings
      </Link>
      <PreferencesScreen mode="settings" onDone={() => router.push("/settings")} />
    </div>
  );
}
