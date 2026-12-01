import type { ExpressionSpecification } from "maplibre-gl";

const FAMILLES: { types: string[]; couleur: string }[] = [
  { types: ["pharmacie"], couleur: "#3987e5" },
  { types: ["clinique"], couleur: "#d95926" },
  { types: ["cabinet_medical", "gynecologie", "pediatrie"], couleur: "#199e70" },
  { types: ["hopital"], couleur: "#c98500" },
  { types: ["opticien"], couleur: "#d55181" },
  { types: ["centre_sante"], couleur: "#0ca30c" },
  { types: ["laboratoire", "radiologie"], couleur: "#9085e9" },
  { types: ["cabinet_dentaire"], couleur: "#e66767" },
];
const AUTRE = { types: ["autre"], couleur: "#8a8984" };

export const COULEUR_PAR_TYPE: ExpressionSpecification = [
  "match",
  ["get", "type"],
  ...FAMILLES.flatMap((f) => [f.types, f.couleur]),
  AUTRE.couleur,
] as unknown as ExpressionSpecification;

export const COULEURS_TYPES: Record<string, string> = Object.fromEntries(
  [...FAMILLES, AUTRE].flatMap((f) => f.types.map((t) => [t, f.couleur])),
);

export function legende(types: Record<string, string>): { libelle: string; couleur: string }[] {
  return [...FAMILLES, AUTRE].map((f) => ({
    libelle: f.types.map((t) => types[t] ?? t).join(", "),
    couleur: f.couleur,
  }));
}

// Rampe ordinale bleue (pas 600 à 150) : plus clair = moins couvert.
export const RAMPE = ["#184f95", "#256abf", "#3987e5", "#6da7ec", "#b7d3f6"];
export const AUCUN = "#6b6a66";

// Couleurs d'état, distinctes de la palette des types.
export const COULEURS_VERIFICATION: Record<string, string> = {
  verifiee: "#12b886",
  corrigee: "#63e6be",
  decalee: "#fd7e14",
  douteuse: "#fab005",
  non_confirmee: "#868e96",
};
