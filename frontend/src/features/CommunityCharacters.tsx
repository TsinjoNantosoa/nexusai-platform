import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Archive, Send, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ErrorNotice, Gate, Loading, PageTitle } from "@/components/shared";
import { getApi } from "@/services/api";
import type { CommunityCharacter } from "@/services/types";

const emptyForm: Omit<CommunityCharacter, "id" | "workflowStatus" | "published"> = {
  name: "",
  category: "",
  description: "",
  personality: "",
  background: "",
  initialGreeting: "",
  avatarRef: "default",
  visibility: "private",
};

export function CommunityCharactersPage() {
  const { t } = useTranslation();
  const query = useQuery({
    queryKey: ["community-characters"],
    queryFn: () => getApi().communityCharacters(),
  });
  const [form, setForm] = useState(emptyForm);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const update = (key: keyof typeof emptyForm, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));
  const create = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await getApi().createCharacter(form);
      setForm(emptyForm);
      await query.refetch();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const submit = async (character: CommunityCharacter) => {
    setBusy(true);
    setError(null);
    try {
      await getApi().submitCharacter(character.id);
      await query.refetch();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const archive = async (character: CommunityCharacter) => {
    setBusy(true);
    setError(null);
    try {
      await getApi().archiveCharacter(character.id);
      await query.refetch();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="page-content">
      <Gate>
        <PageTitle title={t("community.title")} subtitle={t("community.subtitle")} />
        <div className="notice">{t("community.moderationNotice")}</div>
        <form className="form-stack mt-6" onSubmit={(event) => void create(event)}>
          <label>
            {t("community.name")}
            <input
              required
              value={form.name}
              onChange={(event) => update("name", event.target.value)}
            />
          </label>
          <label>
            {t("community.category")}
            <input
              required
              value={form.category}
              onChange={(event) => update("category", event.target.value)}
            />
          </label>
          <label>
            {t("community.description")}
            <textarea
              required
              maxLength={2000}
              value={form.description}
              onChange={(event) => update("description", event.target.value)}
            />
          </label>
          <label>
            {t("community.personality")}
            <textarea
              required
              maxLength={4000}
              value={form.personality}
              onChange={(event) => update("personality", event.target.value)}
            />
          </label>
          <label>
            {t("community.background")}
            <textarea
              maxLength={4000}
              value={form.background}
              onChange={(event) => update("background", event.target.value)}
            />
          </label>
          <Button type="submit" disabled={busy}>
            <Sparkles />
            {t("community.saveDraft")}
          </Button>
        </form>
        {error ? <ErrorNotice error={error} /> : null}
        <section className="mt-10">
          <h2>{t("community.yourCharacters")}</h2>
          {query.isPending ? <Loading /> : null}
          {query.error ? <ErrorNotice error={query.error} /> : null}
          <div className="mt-4 space-y-3">
            {query.data?.map((character) => (
              <article className="admin-item" key={character.id}>
                <div>
                  <h3>{character.name}</h3>
                  <p>{character.description}</p>
                  <span className="text-xs text-muted-foreground">{character.workflowStatus}</span>
                </div>
                <div className="flex gap-2">
                  {character.workflowStatus === "draft" ||
                  character.workflowStatus === "rejected" ? (
                    <Button size="sm" disabled={busy} onClick={() => void submit(character)}>
                      <Send />
                      {t("community.submit")}
                    </Button>
                  ) : null}
                  {character.workflowStatus !== "archived" ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={busy}
                      onClick={() => void archive(character)}
                    >
                      <Archive />
                      {t("community.archive")}
                    </Button>
                  ) : null}
                </div>
              </article>
            ))}
          </div>
        </section>
      </Gate>
    </div>
  );
}
