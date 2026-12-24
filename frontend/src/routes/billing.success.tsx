import { createFileRoute } from "@tanstack/react-router";
import { BillingSuccessPage } from "@/features/Billing";
import { pageHead } from "@/lib/meta";
export const Route = createFileRoute("/billing/success")({
  // Stripe comes back with `order` for a pack and `subscription_attempt` for Premium.
  validateSearch: (
    search: Record<string, unknown>,
  ): { order?: string; subscription_attempt?: string } => ({
    ...(typeof search["order"] === "string" && { order: search["order"] }),
    ...(typeof search["subscription_attempt"] === "string" && {
      subscription_attempt: search["subscription_attempt"],
    }),
  }),
  head: () =>
    pageHead(
      "Vérification du paiement",
      "Vérifiez le statut de votre commande NexusAI sans crédit automatique au retour.",
    ),
  component: Page,
});
function Page() {
  const search = Route.useSearch();
  return (
    <BillingSuccessPage
      {...(search.order && { orderId: search.order })}
      {...(search.subscription_attempt && { subscriptionAttemptId: search.subscription_attempt })}
    />
  );
}
