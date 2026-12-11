import { OnboardingSteps } from "@/components/layout/onboarding-steps";

export default function OnboardingLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <header className="border-b">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between gap-4 px-4">
          <span className="font-semibold tracking-tight">JobPilot</span>
          <OnboardingSteps />
        </div>
      </header>
      <main className="mx-auto w-full max-w-[760px] flex-1 px-4 py-10">{children}</main>
    </>
  );
}
