"""Géocodage d'un fichier à compléter (ADR-0011 à ADR-0014).

Usage : uv run --env-file .env python -m prestataires.geocodage fichier.xlsx [plafond]
"""

import datetime as dt
import hashlib
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import geopandas as gpd
import pandas as pd

from prestataires.croisement import COLONNES as COLONNES_CROISEMENT
from prestataires.croisement import croiser, ecarts_fichier
from prestataires.excel import lire_excel
from prestataires.geo import centres_villes, completer_admin, regions
from prestataires.google import Api, PlafondDepasse, api_google, rechercher
from prestataires.osm import normaliser, rapprocher
from prestataires.schema import valider

CHAMPS_DE_CONTROLE = {
    "ref": "ref_coordonnees",
    "date": "date_coordonnees",
    "controle": "controle",
    "ecart_km": "ecart_km",
}
CHAMPS_TROUVES = ["type", "pays", "ville", "adresse", "latitude", "longitude"]
COLONNES_A_VERIFIER = ["source", "nom", "nom_trouve", "ref", "score", "type", "ville"]
COLONNES_A_VERIFIER += ["pays", "adresse", "latitude", "longitude", "date", "controle", "ecart_km"]
PLAFOND_GOOGLE = 200
CONFIANCE_CENTRE_VILLE = 0.2


@dataclass
class Geocodage:
    """Lignes de travail indexées par ligne Excel et correspondances en attente de décision."""

    lignes: pd.DataFrame
    a_verifier: pd.DataFrame

    @property
    def prestataires(self) -> pd.DataFrame:
        """Lignes dont le pays est connu, au format standard."""
        complets = self.lignes[self.lignes["pays"].notna()].assign(
            type=lambda d: d["type"].fillna("autre"),
            secteur=lambda d: d["secteur"].fillna("inconnu"),
            source="excel",
        )
        complets.insert(0, "id", _identifiants(complets))
        prestataires, _, _ = valider(
            complets,
            pd.DataFrame(columns=["id_prestataire", "assureur", "statut"]),
            pd.DataFrame(columns=["id_prestataire", "code_service"]),
        )
        return prestataires

    @property
    def incomplets(self) -> pd.DataFrame:
        return self.lignes[self.lignes["pays"].isna()]

    @property
    def non_trouves(self) -> pd.DataFrame:
        """Lignes sans position qui n'attendent pas de décision."""
        sans = self.lignes["latitude"].isna() & ~self.lignes.index.isin(self.a_verifier.index)
        return self.lignes[sans]

    @property
    def hors_zone(self) -> pd.DataFrame:
        """Lignes localisées hors du Sénégal et de la Côte d'Ivoire."""
        return self.lignes[self.lignes["latitude"].notna() & self.lignes["pays"].isna()]

    @property
    def lignes_completees(self) -> pd.DataFrame:
        """Toutes les lignes du fichier dans leur ordre, à exporter."""
        return pd.concat([self.prestataires, self.incomplets]).sort_index()


def recherche_google(
    api: Api | None, chemin_cache: Path, plafond: int, aujourdhui: dt.date
) -> Callable[[pd.DataFrame], pd.DataFrame] | None:
    if api is None:
        return None
    return partial(
        rechercher, api=api, chemin_cache=chemin_cache, plafond=plafond, aujourdhui=aujourdhui
    )


def _identifiants(df: pd.DataFrame) -> pd.Series:
    """Empreinte de pays, nom, ville et position arrondie (~11 m) ; les lignes identiques sont
    numérotées."""
    position = df[["latitude", "longitude"]].round(4).astype(str)
    champs = pd.concat([df[["pays", "nom", "ville"]], position], axis=1)
    cles = (
        "|".join("" if pd.isna(valeur) else normaliser(str(valeur)) for valeur in ligne)
        for ligne in champs.itertuples(index=False)
    )
    empreintes = pd.Series(
        ["excel-" + hashlib.sha1(cle.encode()).hexdigest()[:12] for cle in cles],
        index=df.index,
        dtype=object,
    )
    rang = empreintes.groupby(empreintes).cumcount()
    return empreintes.where(rang == 0, empreintes + "-" + (rang + 1).astype(str))


def _source(refs: pd.Series) -> pd.Series:
    return refs.astype("string").str.split(":").str[0]


def _appliquer(df: pd.DataFrame, trouves: pd.DataFrame) -> None:
    acceptes = trouves[trouves["statut"] == "accepte"]
    for champ in CHAMPS_TROUVES:
        df[champ] = df[champ].combine_first(acceptes[champ]).reindex(df.index)
    df["source_coordonnees"] = df["source_coordonnees"].fillna(_source(acceptes["ref"]))
    df["confiance_coordonnees"] = df["confiance_coordonnees"].fillna(acceptes["score"] / 100)
    for champ, cible in CHAMPS_DE_CONTROLE.items():
        df[cible] = df[cible].combine_first(acceptes[champ]).reindex(df.index)


def _douteux(trouves: pd.DataFrame) -> pd.DataFrame:
    douteux = trouves[trouves["statut"] == "a_verifier"]
    return douteux.assign(source=_source(douteux["ref"]))


def geocoder(
    a_completer: pd.DataFrame,
    reference: pd.DataFrame | None,
    limites: gpd.GeoDataFrame,
    localites: pd.DataFrame,
    google: Callable[[pd.DataFrame], pd.DataFrame] | None,
    aujourdhui: dt.date,
) -> Geocodage:
    """Complète les champs vides ; une source à `None` n'est pas interrogée."""
    df = a_completer.copy()
    sans_coordonnees = df["latitude"].isna()
    osm = None
    if reference is not None:
        osm = rapprocher(df[sans_coordonnees], reference)
        osm["date"] = aujourdhui.isoformat()
    if google is not None:
        trouves_google = google(df)
        perimetre = regions(trouves_google["latitude"], trouves_google["longitude"], limites)
        trouves_google.loc[perimetre["pays"].isna(), "statut"] = "aucun"
        a_croiser = trouves_google.index.intersection(df.index[sans_coordonnees])
        trouves = croiser(osm, trouves_google.loc[a_croiser])
        ecarts = ecarts_fichier(df[~sans_coordonnees], trouves_google)
        df.loc[ecarts.index, "controle"] = "ecart_fichier"
        df.loc[ecarts.index, "ecart_km"] = ecarts
    elif osm is not None:
        trouves = osm.assign(controle="osm", ecart_km=float("nan")).reindex(
            columns=COLONNES_CROISEMENT
        )
    else:
        trouves = pd.DataFrame(columns=COLONNES_CROISEMENT)
    _appliquer(df, trouves)

    sans_position = df["latitude"].isna() & ~df.index.isin(_douteux(trouves).index)
    centres = centres_villes(
        df.loc[sans_position, "ville"], df.loc[sans_position, "pays"], localites
    ).dropna()
    df.loc[centres.index, ["latitude", "longitude"]] = centres
    df.loc[centres.index, "source_coordonnees"] = "centre_ville"
    df.loc[centres.index, "confiance_coordonnees"] = CONFIANCE_CENTRE_VILLE
    df.loc[centres.index, "date_coordonnees"] = aujourdhui.isoformat()
    df = completer_admin(df, limites, localites)

    return Geocodage(df, _douteux(trouves).join(df["nom"])[COLONNES_A_VERIFIER])


def cartographier(
    a_completer: pd.DataFrame, limites: gpd.GeoDataFrame, localites: pd.DataFrame
) -> Geocodage:
    """Rattache les lignes qui ont des coordonnées, sans rien chercher (ADR-0019)."""
    vide = pd.DataFrame(columns=COLONNES_A_VERIFIER)
    return Geocodage(completer_admin(a_completer, limites, localites), vide)


def decider(
    resultat: Geocodage,
    ligne: int,
    confirme: bool,
    limites: gpd.GeoDataFrame,
    localites: pd.DataFrame,
) -> Geocodage:
    """Applique ou écarte la correspondance proposée pour une ligne « à vérifier »."""
    lignes = resultat.lignes.copy()
    if confirme:
        _appliquer(lignes, resultat.a_verifier.loc[[ligne]].assign(statut="accepte"))
        lignes = completer_admin(lignes, limites, localites)
    return Geocodage(lignes, resultat.a_verifier.drop(index=ligne))


def main() -> None:
    fichier = Path(sys.argv[1])
    plafond = int(sys.argv[2]) if len(sys.argv) > 2 else PLAFOND_GOOGLE
    interim = Path("data/interim")
    aujourdhui = dt.date.today()
    cle = os.environ.get("GOOGLE_MAPS_API_KEY")
    google = recherche_google(
        api_google(cle) if cle else None, interim / "google_cache.json", plafond, aujourdhui
    )
    try:
        resultat = geocoder(
            lire_excel(fichier),
            pd.read_parquet(interim / "osm_sante.parquet"),
            gpd.read_parquet(interim / "departements.parquet"),
            pd.read_parquet(interim / "osm_localites.parquet"),
            google=google,
            aujourdhui=aujourdhui,
        )
    except PlafondDepasse as erreur:
        sys.exit(f"{erreur} ({plafond}). Relancer avec : {fichier} {erreur.appels}")
    for nom in ("prestataires", "a_verifier", "incomplets"):
        table = getattr(resultat, nom)
        table.to_parquet(Path("data/processed") / f"{fichier.stem}_{nom}.parquet")
        print(f"{nom} : {len(table)} lignes")


if __name__ == "__main__":
    main()
