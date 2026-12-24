import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { characters, type Character, type CharacterId } from "@/lib/characters";
import { catalogueOptions, getApi } from "./api";
export function useSession() {
  return useQuery({
    queryKey: ["session"],
    queryFn: () => getApi().me(),
    retry: false,
    staleTime: Infinity,
  });
}
export function useWallet(enabled = true) {
  return useQuery({
    queryKey: ["wallet"],
    queryFn: () => getApi().wallet(),
    enabled,
    retry: false,
  });
}
/** Finds a character in the served catalogue, then in the one shipped with the application. */
export function useCharacterLookup() {
  const catalogue = useQuery(catalogueOptions);
  return (id: CharacterId): Character | undefined =>
    catalogue.data?.find((row) => row.id === id) ?? characters.find((row) => row.id === id);
}
export function useRefresh() {
  const qc = useQueryClient();
  return async () => {
    await Promise.all(
      [
        "wallet",
        "entries",
        "orders",
        "conversations",
        "conversation",
        "reports",
        "blocked",
        "memories",
        "community-characters",
        "admin-events",
      ].map((key) => qc.invalidateQueries({ queryKey: [key] })),
    );
  };
}
export function useOnline() {
  const [online, setOnline] = useState(true);
  const qc = useQueryClient();
  useEffect(() => {
    const update = () => {
      setOnline(navigator.onLine);
      if (navigator.onLine) void qc.invalidateQueries();
    };
    setOnline(navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, [qc]);
  return online;
}
