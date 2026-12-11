"use client";

import { PreferencesScreen } from "@/components/preferences/preferences-screen";

export default function SettingsPage() {
  return <PreferencesScreen mode="settings" onDone={() => undefined} />;
}
