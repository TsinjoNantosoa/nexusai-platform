import { afterEach, describe, expect, it, vi } from "vitest";
import { HttpApiClient } from "./http";

describe("HttpApiClient portal validation", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("accepts a Stripe-hosted portal URL", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ portal_url: "https://billing.stripe.com/session" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const client = new HttpApiClient("/api");
    client.setCsrfToken("test-csrf-token");

    await expect(client.portal()).resolves.toBe("https://billing.stripe.com/session");
    expect(fetch).toHaveBeenCalledWith(
      "/api/billing/portal",
      expect.objectContaining({ method: "POST", credentials: "include" }),
    );
  });

  it("rejects a portal URL outside the Stripe billing host", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ portal_url: "https://evil.example/collect" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const client = new HttpApiClient("/api");
    client.setCsrfToken("test-csrf-token");

    await expect(client.portal()).rejects.toMatchObject({ code: "portal_url_invalid" });
  });
});
