"""Recherche des prestataires dans Google Places (ADR-0014)."""

import datetime as dt
import json
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import requests
from rapidfuzz import fuzz

from prestataires import libelles
from prestataires.osm import COLONNES_RESULTAT, classer, normaliser

URL = "https://places.googleapis.com/v1/places:searchText"
CHAMPS = "places.id,places.displayName,places.formattedAddress,places.location,places.types"
RESULTATS_PAR_REQUETE = 5
RAYON_CENTRE_M = 5000
TYPES_GOOGLE = {
    "pharmacy": "pharmacie",
    "drugstore": "pharmacie",
    "hospital": "hopital",
    "dentist": "cabinet_dentaire",
    "dental_clinic": "cabinet_dentaire",
    "doctor": "cabinet_medical",
    "medical_lab": "laboratoire",
}

Api = Callable[..., list[dict]]


class PlafondDepasse(Exception):
    def __init__(self, appels: int):
        super().__init__(f"{appels} appels Google nécessaires, au-delà du plafond")
        self.appels = appels


def api_google(cle: str) -> Api:
    def chercher(
        texte: str, pays: str | None, centre: tuple[float, float] | None = None
    ) -> list[dict]:
        corps = {"textQuery": texte, "languageCode": "fr", "pageSize": RESULTATS_PAR_REQUETE}
        if pays:
            corps["regionCode"] = pays
        if centre:
            cercle = {"latitude": centre[0], "longitude": centre[1]}
            corps["locationBias"] = {"circle": {"center": cercle, "radius": RAYON_CENTRE_M}}
        reponse = requests.post(
            URL,
            json=corps,
            headers={"X-Goog-Api-Key": cle, "X-Goog-FieldMask": CHAMPS},
            timeout=30,
        )
        reponse.raise_for_status()
        return reponse.json().get("places", [])

    return chercher


def requete(ligne: pd.Series) -> str:
    morceaux = [ligne["nom"], ligne["ville"], libelles.PAYS.get(ligne["pays"])]
    return ", ".join(m for m in morceaux if pd.notna(m))


def vers_candidats(lieux: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "ref": f"google:{lieu['id']}",
                "nom": lieu["displayName"]["text"],
                "type": next((TYPES_GOOGLE[t] for t in lieu["types"] if t in TYPES_GOOGLE), None),
                "adresse": lieu.get("formattedAddress"),
                "latitude": lieu["location"]["latitude"],
                "longitude": lieu["location"]["longitude"],
            }
            for lieu in lieux
        ],
        columns=["ref", "nom", "type", "adresse", "latitude", "longitude"],
    )


def rechercher(
    a_completer: pd.DataFrame,
    api: Api,
    chemin_cache: Path,
    plafond: int,
    aujourdhui: dt.date,
) -> pd.DataFrame:
    """Meilleure correspondance Google de chaque ligne ; lève PlafondDepasse avant tout appel."""
    cache = json.loads(chemin_cache.read_text()) if chemin_cache.exists() else {}
    cles = {index: (requete(ligne), ligne["pays"]) for index, ligne in a_completer.iterrows()}
    nouvelles = {cle for cle in cles.values() if f"{cle[1]}|{cle[0]}" not in cache}
    if len(nouvelles) > plafond:
        raise PlafondDepasse(len(nouvelles))
    for texte, pays in nouvelles:
        cache[f"{pays}|{texte}"] = {
            "date": aujourdhui.isoformat(),
            "lieux": api(texte, None if pd.isna(pays) else pays),
        }
    if nouvelles:
        chemin_cache.write_text(json.dumps(cache, ensure_ascii=False))

    resultats = {}
    for index, (texte, pays) in cles.items():
        entree = cache[f"{pays}|{texte}"]
        candidats = vers_candidats(entree["lieux"])
        cible = normaliser(a_completer.loc[index, "nom"])
        scores = pd.Series(
            [fuzz.token_sort_ratio(cible, normaliser(nom)) for nom in candidats["nom"]],
            index=candidats.index,
            dtype=float,
        )
        ordre = scores.sort_values(ascending=False)
        statut = classer(ordre.tolist())
        resultats[index] = {"statut": statut, "score": ordre.iloc[0] if len(ordre) else 0}
        if statut != "aucun":
            meilleur = candidats.loc[ordre.index[0]]
            resultats[index] |= meilleur.drop("nom").to_dict() | {
                "nom_trouve": meilleur["nom"],
                "date": entree["date"],
            }
    colonnes = [*COLONNES_RESULTAT, "date"]
    return pd.DataFrame.from_dict(resultats, orient="index").reindex(columns=colonnes)
