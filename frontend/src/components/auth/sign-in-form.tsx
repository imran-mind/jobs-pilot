"use client";

import { useEffect, useRef, useState } from "react";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api/client";
import { OTP_LENGTH, OTP_RESEND_SECONDS } from "@/lib/constants";
import { useRequestOtp, useVerifyOtp } from "@/lib/hooks/use-otp";

const emailSchema = z.email({ message: "Enter a valid email address." });

export function codeErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "otp_invalid") {
      const left = Number(err.details.attempts_left ?? 0);
      return `That code isn't right. ${left} ${left === 1 ? "try" : "tries"} left.`;
    }
    if (err.code === "otp_expired") return "This code has expired. Send a new one.";
    if (err.code === "validation_error") return "Enter the 6-digit code from the email.";
  }
  return "Something went wrong. Check your connection and try again.";
}

function retryAfterOf(err: unknown): number | null {
  if (err instanceof ApiError && err.code === "otp_cooldown") {
    return Number(err.details.retry_after ?? OTP_RESEND_SECONDS);
  }
  return null;
}

export function SignInForm({ onSignedIn }: { onSignedIn: (next: string) => void }) {
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [emailError, setEmailError] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [codeError, setCodeError] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState(0);
  const requestOtp = useRequestOtp();
  const verifyOtp = useVerifyOtp();
  const codeRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  useEffect(() => {
    if (step === "code") codeRef.current?.focus();
  }, [step]);

  async function sendCode(target: string) {
    try {
      await requestOtp.mutateAsync(target);
      setCooldown(OTP_RESEND_SECONDS);
      setStep("code");
      return true;
    } catch (err) {
      const retry = retryAfterOf(err);
      if (retry !== null) {
        setCooldown(retry);
        setStep("code");
        return true;
      }
      setEmailError(
        err instanceof ApiError && err.code === "rate_limited"
          ? "Too many attempts. Try again in a little while."
          : "We couldn't send the code. Please try again.",
      );
      return false;
    }
  }

  async function onEmailSubmit(e: React.FormEvent) {
    e.preventDefault();
    const parsed = emailSchema.safeParse(email.trim());
    if (!parsed.success) {
      setEmailError("Enter a valid email address.");
      return;
    }
    setEmailError(null);
    await sendCode(parsed.data.toLowerCase());
  }

  async function verify(value: string) {
    setCodeError(null);
    try {
      const res = await verifyOtp.mutateAsync({ email: email.trim().toLowerCase(), code: value });
      onSignedIn(res.next);
    } catch (err) {
      setCodeError(codeErrorMessage(err));
    }
  }

  function onCodeChange(raw: string) {
    const digits = raw.replace(/\D/g, "").slice(0, OTP_LENGTH);
    setCode(digits);
    if (digits.length === OTP_LENGTH && !verifyOtp.isPending) void verify(digits);
  }

  async function onResend() {
    setCode("");
    setCodeError(null);
    await sendCode(email.trim().toLowerCase());
  }

  function useDifferentEmail() {
    setStep("email");
    setCode("");
    setCodeError(null);
    setCooldown(0);
  }

  if (step === "email") {
    return (
      <form onSubmit={onEmailSubmit} noValidate className="flex flex-col gap-3">
        <Label htmlFor="email">Email</Label>
        <Input
          id="email"
          type="email"
          autoComplete="email"
          inputMode="email"
          placeholder="you@email.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={emailError ? true : undefined}
          aria-describedby={emailError ? "email-error" : undefined}
        />
        {emailError && (
          <p id="email-error" role="alert" className="text-destructive text-[13px]">
            {emailError}
          </p>
        )}
        <Button type="submit" disabled={requestOtp.isPending}>
          {requestOtp.isPending ? "Sending code…" : "Continue with email"}
        </Button>
      </form>
    );
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (code.length === OTP_LENGTH) void verify(code);
      }}
      className="flex flex-col gap-3"
    >
      <p className="text-[15px]">
        We sent a 6-digit code to <span className="font-medium">{email.trim().toLowerCase()}</span>
      </p>
      <Label htmlFor="code">6-digit code</Label>
      <Input
        id="code"
        ref={codeRef}
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]*"
        maxLength={OTP_LENGTH}
        value={code}
        onChange={(e) => onCodeChange(e.target.value)}
        className="text-center text-[22px] tracking-[0.5em]"
        aria-invalid={codeError ? true : undefined}
        aria-describedby={codeError ? "code-error" : undefined}
      />
      {codeError && (
        <p id="code-error" role="alert" className="text-destructive text-[13px]">
          {codeError}
        </p>
      )}
      <Button type="submit" disabled={code.length !== OTP_LENGTH || verifyOtp.isPending}>
        {verifyOtp.isPending ? "Checking…" : "Sign in"}
      </Button>
      <div className="flex items-center justify-between text-[13px]">
        <Button
          type="button"
          variant="link"
          size="sm"
          className="px-0"
          disabled={cooldown > 0 || requestOtp.isPending}
          onClick={onResend}
        >
          {cooldown > 0 ? `Resend code in ${cooldown}s` : "Resend code"}
        </Button>
        <Button type="button" variant="link" size="sm" className="px-0" onClick={useDifferentEmail}>
          Use a different email
        </Button>
      </div>
    </form>
  );
}
