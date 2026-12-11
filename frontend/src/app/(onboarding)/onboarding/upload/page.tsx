"use client";

import { useRouter } from "next/navigation";

import { UploadScreen } from "@/components/upload/upload-screen";

export default function UploadPage() {
  const router = useRouter();
  return <UploadScreen onBuilt={() => router.push("/onboarding/profile")} />;
}
