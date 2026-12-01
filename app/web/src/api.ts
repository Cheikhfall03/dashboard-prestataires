import type { FeatureCollection, Geometry } from "geojson";

export type Ligne = {
  ligne: number;
  nom: string;
  type: string | null;
  secteur: string | null;
  pays: string | null;
  region: string | null;
  ville: string | null;
  adresse: string | null;
  latitude: number | null;
  longitude: number | null;
  source_coordonnees: string | null;
  confiance_coordonnees: number | null;
  controle: string | null;
  ecart_km: number | null;
};

export type Correspondance = {
  ligne: number;
  source: string;
  nom: string;
  nom_trouve: string;
  score: number;
  type: string | null;
  ville: string | null;
  adresse: string | null;
  latitude: number;
  longitude: number;
  controle: string | null;
  ecart_km: number | null;
};

export type Etat = {
  id: string;
  prestataires: Ligne[];
  a_verifier: Correspondance[];
  incomplets: Ligne[];
  non_trouves: Ligne[];
  hors_zone: Ligne[];
  suggestions: Suggestion[];
  suggestions_sures: number;
};

export type Suggestion = {
  ligne: number;
  decision: "meme" | "different" | "incertain";
  certitude: number;
  raison: string;
};

export type Erreur = {
  ligne: number | null;
  colonne: string | null;
  valeur: string | null;
  regle: string;
};

export type Libelles = {
  types: Record<string, string>;
  pays: Record<string, string>;
  sources: Record<string, string>;
  controles: Record<string, string>;
  verifications: Record<string, string>;
  niveaux: Record<string, string>;
  bornes_habitants: number[];
};

type Region = {
  pays: string;
  region: string;
  population: number;
  prestataires: number;
  habitants_par_prestataire: number | null;
};

export type Analytique = {
  reseau: {
    par_pays: Record<string, number>;
    par_type: Record<string, number>;
    par_region: { pays: string; region: string; prestataires: number }[];
  };
  couverture: {
    classes: number[];
    sans_prestataire: number;
    population_sans_prestataire: number;
    mediane_habitants_par_prestataire: number | null;
    regions_moins_couvertes: Region[];
    regions_mieux_couvertes: Region[];
  };
  qualite: {
    par_source: Record<string, number>;
    par_controle: Record<string, number>;
    confiance_moyenne: number | null;
    part_concordante: number | null;
  };
  ia: {
    lignes_google: number;
    a_verifier_initial: number;
    a_verifier_restant: number;
    decisions_manuelles: number;
    suggestions_demandees: number;
    suggestions_appliquees: number;
  } | null;
};

export const chargerAnalytique = (id: string, type: string) =>
  fetch(`/api/cartographies/${id}/analytique${type ? `?type=${type}` : ""}`).then((r) =>
    lire<Analytique>(r),
  );

type Reponse =
  | { etat: Etat }
  | { erreurs: Erreur[] }
  | { depassement: { appels: number; plafond: number } };

export type OptionsGeocodage = { osm: boolean; google: boolean; plafond: number };

async function lire<T>(reponse: Response): Promise<T> {
  if (!reponse.ok) {
    const texte = await reponse.text();
    const detail = texte.startsWith("{") ? JSON.parse(texte).detail : undefined;
    throw new Error(detail ?? `${reponse.status} ${texte}`);
  }
  return reponse.json();
}

async function envoyer(url: string, fichier: File): Promise<Reponse> {
  const corps = new FormData();
  corps.append("fichier", fichier);
  const reponse = await fetch(url, { method: "POST", body: corps });
  if (reponse.status === 422) return { erreurs: (await reponse.json()).erreurs };
  if (reponse.status === 409) return { depassement: await reponse.json() };
  return { etat: await lire<Etat>(reponse) };
}

export const cartographier = (fichier: File) => envoyer("/api/cartographies", fichier);

export const geocoder = (fichier: File, options: OptionsGeocodage) =>
  envoyer(
    `/api/geocodages?osm=${options.osm}&google=${options.google}&plafond=${options.plafond}`,
    fichier,
  );

export async function decider(id: string, ligne: number, confirme: boolean): Promise<Etat> {
  const reponse = await fetch(`/api/geocodages/${id}/decisions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ligne, confirme }),
  });
  return lire<Etat>(reponse);
}

export const versCartographie = (id: string) =>
  fetch(`/api/geocodages/${id}/cartographie`, { method: "POST" }).then((r) => lire<Etat>(r));

export const chargerConfiguration = () =>
  fetch("/api/configuration").then((r) => lire<{ google: boolean; gemini: boolean }>(r));

export const arbitrer = (id: string) =>
  fetch(`/api/geocodages/${id}/arbitrage`, { method: "POST" }).then((r) => lire<Etat>(r));

export const appliquerArbitrage = (id: string) =>
  fetch(`/api/geocodages/${id}/arbitrage/appliquer`, { method: "POST" }).then((r) => lire<Etat>(r));
export const chargerLibelles = () => fetch("/api/libelles").then((r) => lire<Libelles>(r));
export const chargerDepartements = () =>
  fetch("/api/departements").then((r) => lire<FeatureCollection>(r));

export type Zone = {
  code: string;
  pays: string;
  district: string | null;
  region: string;
  departement: string;
  niveau: "region" | "departement" | "commune" | "sous_prefecture";
  population: number;
  prestataires: number;
  lignes: number[];
  habitants_par_prestataire: number | null;
  pour_100k: number;
  rang: number;
};

export type Niveau = "region" | "departement";
export type Couverture = FeatureCollection<Geometry, Zone> & { bornes: number[] };

export const chargerCouverture = (id: string, type: string, niveau: Niveau) =>
  fetch(`/api/cartographies/${id}/couverture?niveau=${niveau}${type ? `&type=${type}` : ""}`).then((r) =>
    lire<Couverture>(r),
  );

export type ReglagesApp = {
  osm: boolean;
  google: boolean;
  plafond: number;
  modele_gemini: string | null;
};
export type EtatReglages = {
  cles: { google: string | null; gemini: string | null };
  reglages: ReglagesApp;
};
export type Service = "google" | "gemini";

export const chargerReglages = () => fetch("/api/reglages").then((r) => lire<EtatReglages>(r));

export const enregistrerReglages = (reglages: ReglagesApp) =>
  fetch("/api/reglages", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(reglages),
  }).then((r) => lire<EtatReglages>(r));

export const enregistrerCle = (service: Service, valeur: string) =>
  fetch(`/api/reglages/cles/${service}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ valeur }),
  }).then((r) => lire<EtatReglages>(r));

export const testerCle = (service: Service) =>
  fetch(`/api/reglages/cles/${service}/test`, { method: "POST" }).then((r) =>
    lire<{ ok: boolean; message: string }>(r),
  );

export const chargerModeles = () => fetch("/api/reglages/modeles").then((r) => lire<string[]>(r));

export type StatutVerification = "verifiee" | "decalee" | "douteuse" | "non_confirmee" | "corrigee";
export type LigneVerification = {
  ligne: number;
  nom: string;
  type: string | null;
  ville: string | null;
  latitude: number;
  longitude: number;
  statut: StatutVerification;
  source: string | null;
  nom_trouve: string | null;
  score: number | null;
  distance_km: number | null;
  latitude_proposee: number | null;
  longitude_proposee: number | null;
  raison: string | null;
};
export type EtatVerification = {
  id: string;
  lignes: LigneVerification[];
  comptes: Partial<Record<StatutVerification, number>>;
};
export type OptionsVerification = { osm: boolean; google: boolean; gemini: boolean; plafond: number };

export async function verifierPositions(
  id: string,
  o: OptionsVerification,
): Promise<{ etat: EtatVerification } | { depassement: { appels: number; plafond: number } }> {
  const reponse = await fetch(
    `/api/cartographies/${id}/verification?osm=${o.osm}&google=${o.google}&gemini=${o.gemini}&plafond=${o.plafond}`,
    { method: "POST" },
  );
  if (reponse.status === 409) return { depassement: await reponse.json() };
  return { etat: await lire<EtatVerification>(reponse) };
}

export const accepterPosition = (id: string, ligne: number) =>
  fetch(`/api/cartographies/${id}/verification/accepter`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ligne }),
  }).then((r) => lire<EtatVerification>(r));

export const accepterDecalees = (id: string) =>
  fetch(`/api/cartographies/${id}/verification/accepter-decalees`, { method: "POST" }).then((r) =>
    lire<EtatVerification>(r),
  );

export const chargerCartographie = (id: string) =>
  fetch(`/api/cartographies/${id}`).then((r) => lire<Etat>(r));
