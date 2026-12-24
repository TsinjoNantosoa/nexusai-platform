import atlas from "@/assets/atlas.asset.json";
import luna from "@/assets/luna.asset.json";
import nova from "@/assets/nova.asset.json";
import echo from "@/assets/echo.asset.json";

export type CharacterId = string;
export interface Character {
  id: CharacterId;
  name: string;
  category: string;
  image: string;
  tone: string;
  /** Text written by an administrator or an author; shown as is in every language. */
  description?: string | null;
  personality?: string | null;
}
export const characters: Character[] = [
  { id: "atlas", name: "Atlas", category: "tech", image: atlas.url, tone: "electric" },
  { id: "luna", name: "Luna", category: "creative", image: luna.url, tone: "violet" },
  { id: "nova", name: "Nova", category: "productivity", image: nova.url, tone: "success" },
  { id: "echo", name: "Echo", category: "story", image: echo.url, tone: "warning" },
];
/** Texts of a character: its own when it has any, otherwise the bundled translations. */
export function characterText(
  t: (key: string, options: { defaultValue: string }) => string,
  character: Pick<Character, "id" | "category" | "description" | "personality">,
) {
  const text = (key: string, fallback = "") =>
    t(`character.${character.id}.${key}`, { defaultValue: fallback });
  return {
    role: text("role", t(`category.${character.category}`, { defaultValue: character.category })),
    description: character.description || text("desc"),
    personality: character.personality || text("personality"),
    starter: text("starter"),
    tags: text("tags"),
  };
}
