"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ProfileReview } from "@/components/profile/profile-review";
import { useAdvanceOnboarding } from "@/lib/hooks/use-preferences";

export default function ReviewProfilePage() {
  const router = useRouter();
  const advance = useAdvanceOnboarding();
  const [error, setError] = useState<string | null>(null);
  return (
    <ProfileReview
      mode="onboarding"
      onBack={() => router.push("/onboarding/upload")}
      continuing={advance.isPending}
      continueError={error}
      onContinue={async () => {
        setError(null);
        try {
          await advance.mutateAsync("preferences");
          router.push("/onboarding/preferences");
        } catch {
          setError("We couldn't save that. Try again.");
        }
      }}
    />
  );
}
