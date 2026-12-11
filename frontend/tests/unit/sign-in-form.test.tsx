import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SignInForm } from "@/components/auth/sign-in-form";

import { server } from "../mocks/server";

function setup() {
  const onSignedIn = vi.fn();
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}
    >
      <SignInForm onSignedIn={onSignedIn} />
    </QueryClientProvider>,
  );
  return { user, onSignedIn };
}

async function goToCode(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Email"), "Ravi.Menon@example.com");
  await user.click(screen.getByRole("button", { name: "Continue with email" }));
  await screen.findByText(/We sent a 6-digit code to/);
}

describe("SignInForm", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.use(
      http.post("*/api/v1/auth/otp/request", () => new HttpResponse(null, { status: 204 })),
      http.post("*/api/v1/auth/otp/verify", async ({ request }) => {
        const body = (await request.json()) as { code: string };
        if (body.code === "123456") return HttpResponse.json({ next: "/onboarding/upload" });
        if (body.code === "999999")
          return HttpResponse.json(
            { error: { code: "otp_expired", message: "expired", details: {} } },
            { status: 400 },
          );
        return HttpResponse.json(
          { error: { code: "otp_invalid", message: "wrong", details: { attempts_left: 3 } } },
          { status: 400 },
        );
      }),
    );
  });
  afterEach(() => vi.useRealTimers());

  it("validates the email before sending", async () => {
    const { user } = setup();
    await user.type(screen.getByLabelText("Email"), "not-an-email");
    await user.click(screen.getByRole("button", { name: "Continue with email" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter a valid email address.");
  });

  it("switches to the code step and shows the address", async () => {
    const { user } = setup();
    await goToCode(user);
    expect(screen.getByText("ravi.menon@example.com")).toBeInTheDocument();
    const input = screen.getByLabelText("6-digit code");
    expect(input).toHaveAttribute("inputmode", "numeric");
    expect(input).toHaveAttribute("autocomplete", "one-time-code");
    expect(input).toHaveAttribute("maxlength", "6");
  });

  it("auto-submits a pasted 6-digit code", async () => {
    const { user, onSignedIn } = setup();
    await goToCode(user);
    await user.click(screen.getByLabelText("6-digit code"));
    await user.paste("123456");
    await waitFor(() => expect(onSignedIn).toHaveBeenCalledWith("/onboarding/upload"));
  });

  it("shows tries left for a wrong code", async () => {
    const { user } = setup();
    await goToCode(user);
    await user.type(screen.getByLabelText("6-digit code"), "111111");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That code isn't right. 3 tries left.",
    );
  });

  it("shows an expired message", async () => {
    const { user } = setup();
    await goToCode(user);
    await user.type(screen.getByLabelText("6-digit code"), "999999");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This code has expired. Send a new one.",
    );
  });

  it("disables resend for 60 seconds", async () => {
    const { user } = setup();
    await goToCode(user);
    const resend = screen.getByRole("button", { name: /Resend code in 60s/ });
    expect(resend).toBeDisabled();
    for (let i = 0; i < 61; i++) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1000);
      });
    }
    expect(await screen.findByRole("button", { name: "Resend code" })).toBeEnabled();
  });

  it("uses retry_after from a 429", async () => {
    server.use(
      http.post("*/api/v1/auth/otp/request", () =>
        HttpResponse.json(
          { error: { code: "otp_cooldown", message: "wait", details: { retry_after: 42 } } },
          { status: 429 },
        ),
      ),
    );
    const { user } = setup();
    await goToCode(user);
    expect(screen.getByRole("button", { name: /Resend code in 42s/ })).toBeDisabled();
  });

  it("goes back to the email step", async () => {
    const { user } = setup();
    await goToCode(user);
    await user.click(screen.getByRole("button", { name: "Use a different email" }));
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
  });
});
