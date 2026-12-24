import { useState, type FormEvent, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Pencil, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { ErrorNotice, Loading, Status, formatDateTime } from "@/components/shared";
import { characters, characterText, type Character } from "@/lib/characters";
import { catalogueOptions, getApi } from "@/services/api";
import type { AdminCharacter, AdminCharacterUpdate, CharacterCategory } from "@/services/types";

const categories: CharacterCategory[] = ["tech", "creative", "productivity", "story"];

/** What visitors currently read about a platform character. */
function shownCharacter(row: AdminCharacter): Character {
  const art = characters.find((character) => character.id === row.id);
  return {
    id: row.id,
    name: row.name,
    category: row.category,
    image: art?.image ?? "",
    tone: art?.tone ?? "electric",
    description: row.customDescription,
    personality: row.personality,
  };
}

function CharacterEditor({ row, onClose }: { row: AdminCharacter; onClose: () => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  // Only what differs from these values is sent, so the original texts stay translated.
  const [initial] = useState(() => {
    const text = characterText(t, shownCharacter(row));
    return {
      name: row.name,
      category: row.category,
      description: text.description,
      personality: text.personality,
    };
  });
  const [form, setForm] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const custom = !!row.customDescription || !!row.personality;
  const changed = (Object.keys(form) as (keyof typeof form)[]).filter(
    (key) => form[key].trim() !== initial[key].trim(),
  );
  const save = async (input: AdminCharacterUpdate) => {
    setBusy(true);
    setError(null);
    try {
      await getApi().updateCatalogueCharacter(row.id, input);
      await Promise.all(
        [["admin-catalogue"], ["admin-events"], catalogueOptions.queryKey].map((queryKey) =>
          client.invalidateQueries({ queryKey }),
        ),
      );
      toast.success(t("admin.saved"));
      onClose();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void save(Object.fromEntries(changed.map((key) => [key, form[key].trim()])));
  };
  const field = (key: keyof typeof form) => ({
    id: `character-${key}`,
    value: form[key],
    onChange: (event: { target: { value: string } }) =>
      setForm((current) => ({ ...current, [key]: event.target.value })),
  });
  return (
    <form className="form-stack" onSubmit={submit}>
      <div>
        <label htmlFor="character-name">{t("community.name")}</label>
        <input {...field("name")} required maxLength={80} />
      </div>
      <div>
        <label htmlFor="character-category">{t("community.category")}</label>
        <select {...field("category")}>
          {categories.map((key) => (
            <option key={key} value={key}>
              {t(`category.${key}`)}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="character-description">{t("community.description")}</label>
        <textarea {...field("description")} maxLength={2000} rows={3} />
      </div>
      <div>
        <label htmlFor="character-personality">{t("community.personality")}</label>
        <textarea {...field("personality")} maxLength={4000} rows={3} />
      </div>
      <p className="field-hint">{t("admin.editHint")}</p>
      {error ? <ErrorNotice error={error} /> : null}
      <div className="flex flex-wrap justify-end gap-2">
        {custom && (
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            className="mr-auto"
            onClick={() => void save({ description: "", personality: "" })}
          >
            <RotateCcw />
            {t("admin.restore")}
          </Button>
        )}
        <Button type="button" variant="outline" disabled={busy} onClick={onClose}>
          {t("common.cancel")}
        </Button>
        <Button type="submit" disabled={busy || !changed.length || !form.name.trim()}>
          {t("common.save")}
        </Button>
      </div>
    </form>
  );
}

export function AdminCatalogue() {
  const { t } = useTranslation();
  const catalogue = useQuery({
    queryKey: ["admin-catalogue"],
    queryFn: () => getApi().adminCatalogue(),
  });
  const [editing, setEditing] = useState<AdminCharacter | null>(null);
  if (catalogue.isPending) return <Loading />;
  if (catalogue.error)
    return <ErrorNotice error={catalogue.error} retry={() => void catalogue.refetch()} />;
  return (
    <>
      {catalogue.data.map((row) => {
        const character = shownCharacter(row);
        return (
          <div key={row.id} className="admin-item">
            <div className="admin-item-main">
              <img src={character.image} alt={row.name} />
              <div>
                <h3>{row.name}</h3>
                <p>
                  {characterText(t, character).role} · {row.personaVersion}
                </p>
              </div>
            </div>
            <Button
              variant="outline"
              size="sm"
              aria-label={`${t("admin.edit")} — ${row.name}`}
              onClick={() => setEditing(row)}
            >
              <Pencil />
              {t("admin.edit")}
            </Button>
          </div>
        );
      })}
      <Dialog
        open={!!editing}
        onOpenChange={(open) => {
          if (!open) setEditing(null);
        }}
      >
        <DialogContent className="dialog-content max-h-[90dvh] overflow-y-auto">
          <DialogTitle>{t("admin.edit")}</DialogTitle>
          <DialogDescription>{t("admin.editDesc")}</DialogDescription>
          {editing && (
            <CharacterEditor key={editing.id} row={editing} onClose={() => setEditing(null)} />
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}

function Journal({
  title,
  empty,
  rows,
}: {
  title: string;
  empty: string;
  rows: {
    id: string;
    title: string;
    details: (string | null | undefined | false)[];
    createdAt: string;
    status?: ReactNode;
  }[];
}) {
  const { i18n } = useTranslation();
  return (
    <section className="journal" aria-label={title}>
      <h2>
        {title} <span>{rows.length}</span>
      </h2>
      {rows.length ? (
        rows.map((row) => (
          <div className="admin-item" key={row.id}>
            <div>
              <h3>{row.title}</h3>
              <p>
                <time dateTime={row.createdAt}>{formatDateTime(row.createdAt, i18n.language)}</time>
                {row.details.filter(Boolean).map((detail) => ` · ${detail}`)}
              </p>
            </div>
            {row.status}
          </div>
        ))
      ) : (
        <p className="journal-empty">{empty}</p>
      )}
    </section>
  );
}

export function AdminEventsPanel() {
  const { t } = useTranslation();
  const events = useQuery({ queryKey: ["admin-events"], queryFn: () => getApi().adminEvents() });
  if (events.isPending) return <Loading />;
  if (events.error) return <ErrorNotice error={events.error} retry={() => void events.refetch()} />;
  const { webhooks, blockedRequests, audit } = events.data;
  return (
    <>
      <div className="flex justify-end">
        <Button
          variant="ghost"
          size="sm"
          disabled={events.isFetching}
          onClick={() => void events.refetch()}
        >
          <RotateCcw />
          {t("admin.refresh")}
        </Button>
      </div>
      <Journal
        title={t("admin.webhooks")}
        empty={t("admin.webhooksEmpty")}
        rows={webhooks.map((row) => ({
          id: row.id,
          title: row.eventType,
          createdAt: row.createdAt,
          details: [
            row.reference,
            row.retryCount > 1 && t("admin.attempts", { value: row.retryCount }),
            row.errorCode,
          ],
          status: <Status status={row.status} />,
        }))}
      />
      <Journal
        title={t("admin.blockedRequests")}
        empty={t("admin.blockedEmpty")}
        rows={blockedRequests.map((row) => ({
          id: row.id,
          title: t(`error.${row.errorCode}`, { defaultValue: row.errorCode }),
          createdAt: row.createdAt,
          details: [
            characters.find((character) => character.id === row.characterId)?.name ??
              row.characterId,
            row.refunded && t("admin.refunded"),
          ],
        }))}
      />
      <Journal
        title={t("admin.audit")}
        empty={t("admin.auditEmpty")}
        rows={audit.map((row) => ({
          id: row.id,
          title: t(`audit.${row.action}`, { defaultValue: row.action }),
          createdAt: row.createdAt,
          details: [row.entityId ?? row.entityType],
        }))}
      />
    </>
  );
}
