import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { TopNav } from "@/components/layout/top-nav";

vi.mock("next/navigation", () => ({ usePathname: () => "/matches/abc" }));

describe("TopNav", () => {
  it("renders the main links and marks the active one", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <TopNav initials="RM" />
      </QueryClientProvider>,
    );
    for (const name of ["Matches", "Tracker", "Profile", "Digest", "Settings"]) {
      expect(screen.getByRole("link", { name })).toBeInTheDocument();
    }
    expect(screen.getByRole("link", { name: "Matches" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Profile" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("button", { name: "Account menu" })).toHaveTextContent("RM");
  });
});
