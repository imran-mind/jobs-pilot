"use client";

import { useRouter } from "next/navigation";

import { PreferencesScreen } from "@/components/preferences/preferences-screen";

export default function PreferencesPage() {
  const router = useRouter();
  return (
    <PreferencesScreen
      mode="onboarding"
      onBack={() => router.push("/onboarding/profile")}
      onDone={() => router.push("/matches")}
    />
  );
}
