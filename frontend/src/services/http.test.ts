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

describe("HttpApiClient AI API contract", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("maps the published character catalogue without exposing server prompts", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify([
          { id: "atlas", name: "Atlas", category: "tech" },
          { id: "echo", name: "Echo", category: "story" },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const client = new HttpApiClient("/api/v1");
    const catalogue = await client.catalogue();

    expect(catalogue.map((character) => character.id)).toEqual(["atlas", "echo"]);
    expect(catalogue[0]).not.toHaveProperty("systemPrompt");
    expect(fetch).toHaveBeenCalledWith(
      "/api/v1/characters",
      expect.objectContaining({ credentials: "include" }),
    );
  });

  it("sends the idempotency key and consumes delta/done SSE frames", async () => {
    const body = [
      'event: delta\ndata: {"delta":"Bonjour "}\n\n',
      'event: done\ndata: {"message":{"id":"m1","role":"assistant","content":"Bonjour ","createdAt":"2026-12-04T00:00:00Z"}}\n\n',
    ].join("");
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(body));
        controller.close();
      },
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    );

    const client = new HttpApiClient("/api/v1");
    client.setCsrfToken("test-csrf-token");
    const chunks: string[] = [];
    const message = await client.send(
      "conversation-1",
      "Bonjour",
      "request-key-1",
      new AbortController().signal,
      (chunk) => chunks.push(chunk),
      "fr",
    );

    expect(chunks).toEqual(["Bonjour "]);
    expect(message.id).toBe("m1");
    const [path, init] = vi.mocked(fetch).mock.calls[0]!;
    expect(path).toBe("/api/v1/conversations/conversation-1/messages");
    expect(init).toMatchObject({ method: "POST", credentials: "include" });
    expect((init?.headers as Headers).get("Idempotency-Key")).toBe("request-key-1");
    expect((init?.headers as Headers).get("X-CSRF-Token")).toBe("test-csrf-token");
  });

  it("preserves safe provider errors and refund status", async () => {
    const body = 'event: error\ndata: {"code":"ai_provider_unavailable","refunded":true}\n\n';
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(body));
        controller.close();
      },
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    );

    const client = new HttpApiClient("/api/v1");
    client.setCsrfToken("test-csrf-token");
    await expect(
      client.send(
        "conversation-1",
        "Bonjour",
        "request-key-2",
        new AbortController().signal,
        () => undefined,
      ),
    ).rejects.toMatchObject({ code: "ai_provider_unavailable", refunded: true });
  });
});
