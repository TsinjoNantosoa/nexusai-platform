import { createFileRoute } from "@tanstack/react-router";

import { CommunityCharactersPage } from "@/features/CommunityCharacters";
import { pageHead } from "@/lib/meta";

export const Route = createFileRoute("/characters/create")({
  head: () => pageHead("Créer un personnage", "Créez un personnage NexusAI soumis à modération."),
  component: CommunityCharactersPage,
});
