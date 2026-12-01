"""Vérification des positions d'un fichier par OSM, Google et Gemini (ADR-0025)."""

import datetime as dt
import json
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel
from rapidfuzz import fuzz

from prestataires.arbitre import Modele, par_lots
from prestataires.geo import haversine_km
from prestataires.google import Api, PlafondDepasse, vers_candidats
from prestataires.osm import SEUIL_A_VERIFIER, SEUIL_ACCEPTE, normaliser

RAYON_KM = 5.0
SEUIL_VERIFIEE_KM = 0.25
CANDIDATS_PAR_CAS = 3
COLONNES_CANDIDATS = ["source", "ref", "nom", "score", "latitude", "longitude"]
COLONNES = [
    "statut",
    "source",
    "ref",
    "nom_trouve",
    "score",
    "distance_km",
    "latitude",
    "longitude",
]
COLONNES += ["raison"]
CONSIGNE = """Tu vérifies la position de structures de santé du Sénégal et de Côte d'Ivoire.
Pour chaque cas, on donne la structure saisie et des candidats trouvés autour de sa position,
avec leur source, leur score de ressemblance de nom et leur distance à la position saisie.
Dis si un candidat est la même structure. Tiens compte des abréviations, des accents, de
l'ordre des mots et des fautes de frappe ; deux structures au nom générique différentes sont
possibles. decision : « verifiee » si le même candidat est à 250 m ou moins, « decalee » s'il
est plus loin, « non_confirmee » si aucun candidat n'est la même structure. candidat : le
numéro du candidat retenu, ou null. raison : 15 mots au plus, en français.

Cas :
"""


class AvisPosition(BaseModel):
    ligne: int
    decision: Literal["verifiee", "decalee", "non_confirmee"]
    candidat: int | None
    raison: str


def _localisees(lignes: pd.DataFrame) -> pd.DataFrame:
    return lignes.dropna(subset=["latitude", "longitude"])


def _score(nom: str, autre: str) -> float:
    return fuzz.token_sort_ratio(normaliser(nom), normaliser(autre))


def _table(candidats: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(candidats, columns=["ligne", *COLONNES_CANDIDATS]).set_index("ligne")


def candidats_osm(lignes: pd.DataFrame, reference: pd.DataFrame) -> pd.DataFrame:
    """Structures OSM de nom proche à moins de RAYON_KM de chaque position."""
    trouves = []
    for ligne, saisie in _localisees(lignes).iterrows():
        distances = haversine_km(
            saisie["latitude"],
            saisie["longitude"],
            reference["latitude"].to_numpy(),
            reference["longitude"].to_numpy(),
        )
        for _, c in reference[np.asarray(distances) <= RAYON_KM].iterrows():
            score = _score(saisie["nom"], c["nom"])
            if score >= SEUIL_A_VERIFIER:
                trouves.append(
                    {"ligne": ligne, "source": "osm", "ref": f"osm:{c['id_osm']}", "nom": c["nom"]}
                    | {"score": score, "latitude": c["latitude"], "longitude": c["longitude"]}
                )
    return _table(trouves)


def _requete(saisie: pd.Series) -> str:
    ville = saisie.get("ville")
    return saisie["nom"] if pd.isna(ville) else f"{saisie['nom']}, {ville}"


def candidats_google(
    lignes: pd.DataFrame, api: Api, chemin_cache: Path, plafond: int, aujourdhui: dt.date
) -> pd.DataFrame:
    """Recherche Google centrée sur chaque position ; lève PlafondDepasse avant tout appel."""
    cache = json.loads(chemin_cache.read_text()) if chemin_cache.exists() else {}
    localisees = _localisees(lignes)
    cles = {
        ligne: f"{_requete(s)}|{s['latitude']:.4f}|{s['longitude']:.4f}"
        for ligne, s in localisees.iterrows()
    }
    nouvelles = {cle: ligne for ligne, cle in cles.items() if cle not in cache}
    if len(nouvelles) > plafond:
        raise PlafondDepasse(len(nouvelles))
    for cle, ligne in nouvelles.items():
        saisie = localisees.loc[ligne]
        pays = saisie.get("pays")
        cache[cle] = {
            "date": aujourdhui.isoformat(),
            "lieux": api(
                _requete(saisie),
                None if pd.isna(pays) else pays,
                centre=(saisie["latitude"], saisie["longitude"]),
            ),
        }
    if nouvelles:
        chemin_cache.write_text(json.dumps(cache, ensure_ascii=False))

    trouves = []
    for ligne, cle in cles.items():
        for _, c in vers_candidats(cache[cle]["lieux"]).iterrows():
            score = _score(localisees.loc[ligne, "nom"], c["nom"])
            if score >= SEUIL_A_VERIFIER:
                trouves.append(
                    {"ligne": ligne, "source": "google", "ref": c["ref"], "nom": c["nom"]}
                    | {"score": score, "latitude": c["latitude"], "longitude": c["longitude"]}
                )
    return _table(trouves)


def _candidats_de(ligne, saisie: pd.Series, candidats: pd.DataFrame) -> pd.DataFrame:
    propres = candidats[candidats.index == ligne].reset_index(drop=True)
    propres["distance_km"] = np.asarray(
        haversine_km(
            saisie["latitude"],
            saisie["longitude"],
            propres["latitude"].to_numpy(dtype=float),
            propres["longitude"].to_numpy(dtype=float),
        ),
        dtype=float,
    )
    return propres.sort_values(["score", "distance_km"], ascending=[False, True]).reset_index(
        drop=True
    )


def _retenu(statut: str, c: pd.Series) -> dict:
    return {
        "statut": statut,
        "source": c["source"],
        "ref": c["ref"],
        "nom_trouve": c["nom"],
        "score": c["score"],
        "distance_km": c["distance_km"],
        "latitude": c["latitude"],
        "longitude": c["longitude"],
    }


def statuer(lignes: pd.DataFrame, candidats: pd.DataFrame) -> pd.DataFrame:
    statuts = {}
    for ligne, saisie in _localisees(lignes).iterrows():
        propres = _candidats_de(ligne, saisie, candidats)
        surs = propres[propres["score"] >= SEUIL_ACCEPTE]
        proches = surs[surs["distance_km"] <= SEUIL_VERIFIEE_KM]
        if len(proches):
            statuts[ligne] = _retenu("verifiee", proches.iloc[0])
        elif len(surs):
            meilleur = surs.iloc[0]
            autres = surs[surs["source"] != meilleur["source"]]
            ecarts = haversine_km(
                meilleur["latitude"],
                meilleur["longitude"],
                autres["latitude"].to_numpy(dtype=float),
                autres["longitude"].to_numpy(dtype=float),
            )
            desaccord = bool((np.asarray(ecarts) > SEUIL_VERIFIEE_KM).any())
            statuts[ligne] = _retenu("douteuse" if desaccord else "decalee", meilleur)
        elif len(propres):
            statuts[ligne] = _retenu("douteuse", propres.iloc[0])
        else:
            statuts[ligne] = {"statut": "non_confirmee"}
    tableau = pd.DataFrame.from_dict(statuts, orient="index").reindex(columns=COLONNES)
    texte = ["statut", "source", "ref", "nom_trouve", "raison"]
    return tableau.astype(dict.fromkeys(texte, object))


def arbitrer_positions(
    lignes: pd.DataFrame,
    statuts: pd.DataFrame,
    candidats: pd.DataFrame,
    modele: Modele,
    chemin_cache: Path,
) -> pd.DataFrame:
    """Gemini tranche les lignes douteuses ; un avis qui désigne un candidat absent est ignoré."""
    statuts = statuts.copy()
    proposes = {}
    cas = []
    for ligne in statuts.index[statuts["statut"] == "douteuse"]:
        saisie = lignes.loc[ligne]
        proposes[ligne] = _candidats_de(ligne, saisie, candidats).head(CANDIDATS_PAR_CAS)
        cas.append(
            {
                "ligne": int(ligne),
                "saisi": {
                    c: None if pd.isna(saisie[c]) else saisie[c] for c in ("nom", "type", "ville")
                },
                "candidats": [
                    {
                        "numero": i,
                        "nom": c["nom"],
                        "source": c["source"],
                        "score": round(float(c["score"])),
                        "distance_km": round(float(c["distance_km"]), 2),
                    }
                    for i, c in proposes[ligne].iterrows()
                ],
            }
        )
    for ligne, avis in par_lots(cas, modele, chemin_cache, AvisPosition).items():
        choix = proposes[ligne]
        if avis["decision"] == "non_confirmee":
            statuts.loc[ligne] = pd.Series({"statut": "non_confirmee", "raison": avis["raison"]})
        elif avis["candidat"] is not None and 0 <= avis["candidat"] < len(choix):
            retenu = _retenu(avis["decision"], choix.iloc[avis["candidat"]])
            statuts.loc[ligne] = pd.Series(retenu | {"raison": avis["raison"]})
    return statuts


def accepter(
    lignes: pd.DataFrame, statuts: pd.DataFrame, ligne: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Remplace la position du fichier par la position proposée pour cette ligne."""
    proposition = statuts.loc[ligne]
    if pd.isna(proposition["latitude"]):
        raise ValueError("aucune position proposée pour cette ligne")
    lignes, statuts = lignes.copy(), statuts.copy()
    lignes.loc[ligne, ["latitude", "longitude"]] = [
        proposition["latitude"],
        proposition["longitude"],
    ]
    lignes.loc[ligne, "source_coordonnees"] = proposition["source"]
    lignes.loc[ligne, "confiance_coordonnees"] = proposition["score"] / 100
    lignes.loc[ligne, "ref_coordonnees"] = proposition["ref"]
    lignes.loc[ligne, ["pays", "region", "ville"]] = None
    statuts.loc[ligne, "statut"] = "corrigee"
    return lignes, statuts


def rapport(lignes: pd.DataFrame, statuts: pd.DataFrame) -> pd.DataFrame:
    """Saisie et verdict côte à côte, une ligne par position vérifiée."""
    saisies = lignes.loc[statuts.index, ["nom", "type", "ville", "latitude", "longitude"]]
    proposees = statuts.rename(
        columns={"latitude": "latitude_proposee", "longitude": "longitude_proposee"}
    )
    return saisies.join(proposees)
