import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import {
  ThresholdPreviewLine,
  formatPerDay,
  previewLine,
  thresholdHint,
} from "@/components/preferences/threshold-preview";

import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

describe("threshold preview copy", () => {
  it("hints a lower bar when nothing would have come", () => {
    expect(thresholdHint(0, 10)).toBe("Try a lower bar or wider filters");
  });

  it("says only the top max are sent when there are more", () => {
    expect(thresholdHint(14.2, 10)).toBe("You'll get your top 10");
  });

  it("has no hint inside the range", () => {
    expect(thresholdHint(0.3, 10)).toBeNull();
    expect(thresholdHint(10, 10)).toBeNull();
  });

  it("formats the per-day estimate", () => {
    expect(formatPerDay(0)).toBe("0");
    expect(formatPerDay(0.4)).toBe("fewer than 1");
    expect(formatPerDay(2.6)).toBe("~3");
    expect(previewLine(2.6)).toBe("Last week you'd have got ~3 jobs a day");
    expect(previewLine(1)).toBe("Last week you'd have got ~1 job a day");
  });
});

describe("ThresholdPreviewLine", () => {
  it("shows the estimate and hint from the API", async () => {
    renderWithQuery(<ThresholdPreviewLine threshold={90} max={10} />);
    expect(await screen.findByTestId("threshold-preview")).toHaveTextContent(
      "Last week you'd have got 0 jobs a day. Try a lower bar or wider filters.",
    );
  });

  it("hides when the estimate is unavailable", async () => {
    server.use(
      http.get("*/api/v1/preferences/threshold-preview", () =>
        HttpResponse.json({ error: { code: "profile_required", message: "x" } }, { status: 409 }),
      ),
    );
    const { container } = renderWithQuery(<ThresholdPreviewLine threshold={75} max={10} />);
    await new Promise((r) => setTimeout(r, 50));
    expect(container).toBeEmptyDOMElement();
  });
});
