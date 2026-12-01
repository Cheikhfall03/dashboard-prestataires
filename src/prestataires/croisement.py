"""Contrôle croisé des correspondances OpenStreetMap et Google (ADR-0022)."""

import pandas as pd

from prestataires.geo import haversine_km
from prestataires.osm import COLONNES_RESULTAT

SEUIL_CONCORDANCE_KM = 0.25
SEUIL_ECART_KM = 1.0
COLONNES = [*COLONNES_RESULTAT, "date", "controle", "ecart_km"]


def _trouve(resultats: pd.DataFrame | None, ligne) -> dict | None:
    if resultats is None or ligne not in resultats.index:
        return None
    r = resultats.loc[ligne].to_dict()
    return None if r["statut"] == "aucun" else r


def croiser(osm: pd.DataFrame | None, google: pd.DataFrame) -> pd.DataFrame:
    """Une correspondance retenue par ligne, avec son contrôle et l'écart entre sources."""
    lignes = google.index if osm is None else osm.index.union(google.index)
    resultats = {}
    for ligne in lignes:
        o, g = _trouve(osm, ligne), _trouve(google, ligne)
        if o is None and g is None:
            resultats[ligne] = {"statut": "aucun", "score": 0}
        elif o is None or g is None:
            retenu = o or g
            resultats[ligne] = retenu | {"controle": "osm" if o else "google"}
        else:
            ecart = float(
                haversine_km(o["latitude"], o["longitude"], g["latitude"], g["longitude"])
            )
            sure = "accepte" in (o["statut"], g["statut"])
            if ecart <= SEUIL_CONCORDANCE_KM:
                resultats[ligne] = o | {
                    "statut": "accepte",
                    "score": max(o["score"], g["score"]),
                    "controle": "concordant",
                }
            elif ecart <= SEUIL_ECART_KM:
                resultats[ligne] = o | {
                    "statut": "accepte" if sure else "a_verifier",
                    "controle": "proche",
                }
            else:
                meilleur = o if o["score"] >= g["score"] else g
                resultats[ligne] = meilleur | {"statut": "a_verifier", "controle": "divergent"}
            resultats[ligne]["ecart_km"] = ecart
    return pd.DataFrame.from_dict(resultats, orient="index").reindex(columns=COLONNES)


def ecarts_fichier(lignes: pd.DataFrame, google: pd.DataFrame) -> pd.Series:
    """Distance (km) entre les coordonnées du fichier et Google, quand elle dépasse le seuil."""
    communes = lignes.index.intersection(google.index[google["statut"] == "accepte"])
    saisies = lignes.loc[communes].dropna(subset=["latitude", "longitude"])
    trouvees = google.loc[saisies.index]
    ecarts = pd.Series(
        haversine_km(
            saisies["latitude"].to_numpy(dtype=float),
            saisies["longitude"].to_numpy(dtype=float),
            trouvees["latitude"].to_numpy(dtype=float),
            trouvees["longitude"].to_numpy(dtype=float),
        ),
        index=saisies.index,
        dtype=float,
    )
    return ecarts[ecarts > SEUIL_ECART_KM]
