"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { SignInForm } from "@/components/auth/sign-in-form";
import { onboardingPath, useMe } from "@/lib/hooks/use-me";

const STEPS = [
  "Upload your resume and LinkedIn PDF once.",
  "Set your match bar: only jobs above it reach you.",
  "Get one email a day with the few that fit, and a tailored resume for each.",
];

export default function SignInPage() {
  const router = useRouter();
  const me = useMe({ redirectOn401: false });

  useEffect(() => {
    if (me.data) router.replace(onboardingPath(me.data));
  }, [me.data, router]);

  return (
    <main className="mx-auto grid w-full max-w-5xl flex-1 gap-12 px-4 py-12 md:grid-cols-2 md:py-20">
      <section>
        <p className="mb-6 font-semibold tracking-tight">JobPilot</p>
        <h1 className="text-[32px] leading-tight font-semibold tracking-tight">
          The few jobs worth your time, every morning.
        </h1>
        <ol className="mt-8 flex flex-col gap-4">
          {STEPS.map((text, i) => (
            <li key={text} className="flex gap-3 text-[15px]">
              <span className="flex size-6 shrink-0 items-center justify-center rounded-full border text-[13px]">
                {i + 1}
              </span>
              {text}
            </li>
          ))}
        </ol>
      </section>
      <section aria-labelledby="sign-in-heading" className="md:pt-10">
        <h2 id="sign-in-heading" className="mb-4 text-[18px] font-semibold">
          Sign in
        </h2>
        <SignInForm onSignedIn={(next) => router.replace(next)} />
        <p className="text-muted-foreground mt-8 text-[13px]">
          We never log in to your LinkedIn or apply on your behalf. Delete your data anytime.
        </p>
        <p className="text-muted-foreground mt-2 text-[13px]">Free while in early access.</p>
      </section>
    </main>
  );
}
