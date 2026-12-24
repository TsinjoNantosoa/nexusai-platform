import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import i18n from "@/i18n";
import { characterText, characters } from "@/lib/characters";
import { ApiError, type AdminCharacter, type AdminEvents } from "@/services/types";
import { AdminCatalogue, AdminEventsPanel } from "./AdminPanels";

const api = {
  adminCatalogue: vi.fn(),
  updateCatalogueCharacter: vi.fn(),
  adminEvents: vi.fn(),
};
vi.mock("@/services/api", () => ({
  isMock: false,
  getApi: () => api,
  catalogueOptions: { queryKey: ["catalogue"] },
}));

const atlas: AdminCharacter = {
  id: "atlas",
  name: "Atlas",
  category: "tech",
  customDescription: null,
  personality: null,
  personaVersion: "atlas-v1",
  published: true,
  updatedAt: "2026-12-24T08:00:00Z",
};
const show = (panel: React.ReactElement) =>
  render(<QueryClientProvider client={new QueryClient()}>{panel}</QueryClientProvider>);

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

describe("Texts of a character", () => {
  const t = i18n.getFixedT("en") as Parameters<typeof characterText>[0];
  it("uses the translations until a text is edited", () => {
    const original = characterText(t, characters[0]!);
    expect(original.role).toBe("Technical mentor");
    expect(original.description).toContain("Untangle complex problems");
    const edited = characterText(t, { ...characters[0]!, description: "Your software mentor." });
    expect(edited.description).toBe("Your software mentor.");
    expect(edited.personality).toBe(original.personality);
  });
  it("shows a community character without translation keys", () => {
    expect(
      characterText(t, { id: "guide-1a2b", category: "story", description: "A calm guide." }),
    ).toEqual({
      role: "Storytelling",
      description: "A calm guide.",
      personality: "",
      starter: "",
      tags: "",
    });
  });
});

describe("Catalogue editing", () => {
  it("sends only what changed", async () => {
    api.adminCatalogue.mockResolvedValue([atlas]);
    api.updateCatalogueCharacter.mockResolvedValue({ ...atlas, name: "Atlas Pro" });
    show(<AdminCatalogue />);
    fireEvent.click(await screen.findByRole("button", { name: /Atlas/ }));
    const dialog = within(screen.getByRole("dialog"));
    const save = dialog.getByRole("button", { name: "Enregistrer" });
    expect(save).toBeDisabled();
    expect(dialog.queryByRole("button", { name: "Textes d’origine" })).toBeNull();
    fireEvent.change(dialog.getByLabelText("Nom"), { target: { value: " Atlas Pro " } });
    fireEvent.click(save);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(api.updateCatalogueCharacter).toHaveBeenCalledExactlyOnceWith("atlas", {
      name: "Atlas Pro",
    });
    expect(api.adminCatalogue).toHaveBeenCalledTimes(2);
  });

  it("restores the original texts and keeps the form open after a refusal", async () => {
    api.adminCatalogue.mockResolvedValue([{ ...atlas, customDescription: "Mentor." }]);
    api.updateCatalogueCharacter.mockRejectedValue(new ApiError("content_rejected", 422));
    show(<AdminCatalogue />);
    fireEvent.click(await screen.findByRole("button", { name: /Atlas/ }));
    expect(screen.getByLabelText("Description")).toHaveValue("Mentor.");
    fireEvent.click(screen.getByRole("button", { name: "Textes d’origine" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("refusé par la modération");
    expect(api.updateCatalogueCharacter).toHaveBeenCalledWith("atlas", {
      description: "",
      personality: "",
    });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});

describe("Events", () => {
  it("shows the three journals in plain words", async () => {
    const createdAt = "2026-12-24T08:00:00Z";
    api.adminEvents.mockResolvedValue({
      webhooks: [
        {
          id: "w1",
          reference: "evt_1",
          eventType: "invoice.paid",
          status: "review",
          retryCount: 3,
          errorCode: "invoice_product_mismatch",
          createdAt,
        },
      ],
      blockedRequests: [
        { id: "b1", characterId: "nova", errorCode: "ai_timeout", refunded: true, createdAt },
        { id: "b2", characterId: "guide-1", errorCode: "new_code", refunded: false, createdAt },
      ],
      audit: [
        {
          id: "a1",
          action: "character_edited",
          entityType: "character",
          entityId: "atlas",
          createdAt,
        },
      ],
    } satisfies AdminEvents);
    show(<AdminEventsPanel />);
    const webhooks = within(await screen.findByRole("region", { name: "Webhooks Stripe" }));
    expect(webhooks.getByText("invoice.paid")).toBeInTheDocument();
    expect(webhooks.getByText("À vérifier")).toBeInTheDocument();
    expect(webhooks.getByText(/evt_1 · 3 tentatives · invoice_product_mismatch/)).toBeVisible();
    expect(screen.getByText("Le délai du fournisseur IA a été dépassé.")).toBeInTheDocument();
    expect(screen.getByText(/Nova · gemmes restituées/)).toBeInTheDocument();
    expect(screen.getByText("new_code")).toBeInTheDocument();
    expect(screen.getByText("Personnage du catalogue modifié")).toBeInTheDocument();
  });

  it("says when nothing happened, and reports a failure without inventing data", async () => {
    api.adminEvents.mockResolvedValueOnce({ webhooks: [], blockedRequests: [], audit: [] });
    const view = show(<AdminEventsPanel />);
    expect(await screen.findByText("Aucun événement Stripe reçu.")).toBeInTheDocument();
    view.unmount();
    api.adminEvents.mockRejectedValue(new ApiError("forbidden", 403));
    show(<AdminEventsPanel />);
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument(), { timeout: 9000 });
    expect(screen.queryByText("Aucun événement Stripe reçu.")).toBeNull();
  }, 12_000);
});
