import type { LigneVerification } from "./api";

export function options(libelles: Record<string, string>) {
  return Object.entries(libelles).map(([value, label]) => ({ value, label }));
}

export type Selection =
  | { type: "point"; ligne: number }
  | { type: "zone"; code: string }
  | { type: "candidat"; ligne: number }
  | null;

export type Vue = "carte" | "couverture" | "verification" | "geocodage" | "analytique" | "reglages";

export const aProposer = (l: LigneVerification) =>
  l.latitude_proposee !== null && (l.statut === "decalee" || l.statut === "douteuse");
