import { describe, expect, it } from "vitest";

import {
  formatUsd,
  usageGraphLabel,
  usageLine,
  formatClock,
  formatLocalDate,
  formatLocalTime,
  formatMoney,
  initials,
  relativeTime,
} from "@/lib/format";

const now = new Date("2026-12-11T02:30:00Z");

describe("relativeTime", () => {
  it.each([
    ["2026-12-11T02:10:00Z", "just now"],
    ["2026-12-10T23:30:00Z", "3 hours ago"],
    ["2026-12-10T02:00:00Z", "1 day ago"],
    ["2026-12-06T02:00:00Z", "5 days ago"],
    ["2026-11-20T02:00:00Z", "3 weeks ago"],
  ])("%s → %s", (iso, expected) => {
    expect(relativeTime(iso, now)).toBe(expected);
  });
});

describe("formatMoney", () => {
  it("formats INR ranges in lakhs", () => {
    expect(formatMoney({ amount_min: 4_800_000, amount_max: 6_200_000, currency: "INR" })).toBe(
      "₹48–62 L",
    );
  });
  it("formats USD with $ and k", () => {
    expect(formatMoney({ amount_min: 150_000, amount_max: 180_000, currency: "USD" })).toBe(
      "$150k–180k",
    );
  });
  it("formats a single EUR amount", () => {
    expect(formatMoney({ amount_min: 70_000, amount_max: null, currency: "EUR" })).toBe("€70k");
  });
  it("returns null when salary unknown", () => {
    expect(formatMoney(null)).toBeNull();
    expect(formatMoney({ currency: "USD" })).toBeNull();
  });
});

describe("times", () => {
  it("shows 8:00 AM IST in Asia/Kolkata", () => {
    expect(formatLocalTime("2026-12-11T02:30:00Z", "Asia/Kolkata")).toBe("8:00 AM IST");
  });
  it("formats stored HH:MM", () => {
    expect(formatClock("08:00")).toBe("8:00 AM");
    expect(formatClock("18:30")).toBe("6:30 PM");
    expect(formatClock("00:15")).toBe("12:15 AM");
  });
  it("formats digest dates", () => {
    expect(formatLocalDate("2026-12-11")).toBe("Fri, 11 Dec");
  });
});

describe("initials", () => {
  it("uses name or email", () => {
    expect(initials("Ravi Menon")).toBe("RM");
    expect(initials(null, "ravi.menon@example.com")).toBe("RM");
  });
});

describe("usage", () => {
  it("formats dollars for the settings line", () => {
    expect(formatUsd(0)).toBe("$0.00");
    expect(formatUsd(0.004)).toBe("<$0.01");
    expect(formatUsd(0.005)).toBe("$0.01");
    expect(formatUsd(12.345)).toBe("$12.35");
    expect(usageLine(0.4312)).toBe("This month: $0.43 in AI usage");
    expect(usageGraphLabel("tailoring")).toBe("Tailored resumes");
    expect(usageGraphLabel("something_new")).toBe("Other");
  });
});
