import type { ReactNode } from "react";
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import "@/i18n";
import { ApiError, type SubscriptionAttempt } from "@/services/types";
import { Route } from "@/routes/billing.success";
import { BillingSuccessPage } from "./Billing";

const api = {
  me: vi.fn(),
  order: vi.fn(),
  subscriptionAttempt: vi.fn(),
};
vi.mock("@/services/api", () => ({
  isMock: false,
  getApi: () => api,
  catalogueOptions: { queryKey: ["catalogue"] },
  productsOptions: { queryKey: ["products"] },
}));
vi.mock("@tanstack/react-router", async (original) => ({
  ...(await original<typeof import("@tanstack/react-router")>()),
  Link: ({ children, to }: { children: ReactNode; to: string }) => <a href={to}>{children}</a>,
}));

const attempt = (status: SubscriptionAttempt["status"], gems = 0): SubscriptionAttempt => ({
  id: "attempt-1",
  status,
  gems,
  createdAt: "2026-12-24T08:00:00Z",
});
const show = async (props: Parameters<typeof BillingSuccessPage>[0]) => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <BillingSuccessPage {...props} />
    </QueryClientProvider>,
  );
  await wait(20);
};
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const title = () => screen.getByRole("heading", { level: 1 }).textContent;

beforeEach(() => {
  vi.useFakeTimers();
  vi.resetAllMocks();
  api.me.mockResolvedValue({ id: "u1", email: "lea@example.test", admin: false });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("Return from Stripe", () => {
  it("keeps the identifier of a pack or of a subscription, and nothing else", () => {
    const validate = Route.options.validateSearch as (search: Record<string, unknown>) => unknown;
    expect(validate({ order: "o1" })).toEqual({ order: "o1" });
    expect(validate({ subscription_attempt: "a1", session_id: "cs_test_1" })).toEqual({
      subscription_attempt: "a1",
    });
    expect(validate({ order: 12 })).toEqual({});
  });

  it("follows a subscription until its paid invoice is credited", async () => {
    api.subscriptionAttempt
      .mockResolvedValueOnce(attempt("pending"))
      .mockResolvedValueOnce(attempt("processing"))
      .mockResolvedValue(attempt("fulfilled", 1500));
    await show({ subscriptionAttemptId: "attempt-1" });
    expect(title()).toBe("Confirmation en attente");
    expect(screen.queryByText(/\+1500/)).toBeNull();
    await wait(2500);
    expect(title()).toBe("Paiement confirmé, attribution en attente");
    await wait(2500);
    expect(title()).toBe("Abonnement Premium actif");
    expect(screen.getByText(/\+1500/)).toBeInTheDocument();
    await wait(10_000);
    expect(api.subscriptionAttempt).toHaveBeenCalledTimes(3);
    expect(api.subscriptionAttempt).toHaveBeenCalledWith("attempt-1");
    expect(api.order).not.toHaveBeenCalled();
  });

  it.each([
    ["review", "Paiement en revue"],
    ["failed", "Le paiement n’a pas abouti"],
    ["expired", "Le paiement n’a pas abouti"],
  ] as const)("stops on a subscription that is %s", async (status, expected) => {
    api.subscriptionAttempt.mockResolvedValue(attempt(status));
    await show({ subscriptionAttemptId: "attempt-1" });
    await wait(10_000);
    expect(title()).toBe(expected);
    expect(api.subscriptionAttempt).toHaveBeenCalledTimes(1);
  });

  it("says not found only when the service says so", async () => {
    api.subscriptionAttempt.mockRejectedValue(
      new ApiError("subscription_attempt_not_found", 404, "req-1"),
    );
    await show({ subscriptionAttemptId: "someone-else" });
    expect(title()).toBe("Abonnement introuvable");
  });

  it("checks again after an interruption instead of losing the payment", async () => {
    api.subscriptionAttempt
      .mockRejectedValueOnce(new ApiError("network", 0))
      .mockResolvedValue(attempt("fulfilled", 1500));
    await show({ subscriptionAttemptId: "attempt-1" });
    expect(title()).toBe("Vérification du paiement…");
    expect(screen.getByRole("alert")).toBeInTheDocument();
    await wait(2500);
    expect(title()).toBe("Abonnement Premium actif");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("still confirms the order of a pack", async () => {
    api.order.mockResolvedValue({
      id: "o1",
      sku: "starter",
      status: "paid",
      fulfillmentStatus: "fulfilled",
      gems: 100,
      priceCents: 299,
      createdAt: "2026-12-24T08:00:00Z",
    });
    await show({ orderId: "o1" });
    expect(title()).toBe("Commande confirmée");
    expect(api.subscriptionAttempt).not.toHaveBeenCalled();
  });
});
