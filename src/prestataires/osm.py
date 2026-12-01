"""Recherche des prestataires dans OpenStreetMap (ADR-0012).

Extrait : uv run python -m prestataires.osm
"""

import re
import unicodedata
from pathlib import Path

import pandas as pd
import requests
from rapidfuzz import fuzz, process

OVERPASS = "https://overpass-api.de/api/interpreter"
CLIENT = "dashboard-prestataires/0.1"
REQUETE = """[out:json][timeout:180];
area["ISO3166-1"="{pays}"][admin_level=2]->.a;
(nwr[amenity~"^(hospital|clinic|doctors|dentist|pharmacy)$"](area.a);nwr[healthcare](area.a););
out center tags;"""
REQUETE_LOCALITES = """[out:json][timeout:180];
area["ISO3166-1"="{pays}"][admin_level=2]->.a;
node[place~"^(city|town|village)$"][name](area.a);
out;"""
TYPES_OSM = {
    "pharmacy": "pharmacie",
    "hospital": "hopital",
    "clinic": "clinique",
    "doctors": "cabinet_medical",
    "dentist": "cabinet_dentaire",
    "laboratory": "laboratoire",
    "optometrist": "opticien",
}
COLONNES_REFERENCE = ["id_osm", "nom", "type", "pays", "ville", "adresse", "latitude", "longitude"]
COLONNES_RESULTAT = ["statut", "score", "ref", "nom_trouve", *COLONNES_REFERENCE[2:]]
SEUIL_ACCEPTE = 90
SEUIL_A_VERIFIER = 75
AVANCE_MINIMALE = 5


def telecharger(requete: str, pays: str) -> list[dict]:
    reponse = requests.post(
        OVERPASS,
        data={"data": requete.format(pays=pays)},
        headers={"User-Agent": CLIENT},
        timeout=300,
    )
    reponse.raise_for_status()
    return reponse.json()["elements"]


def vers_reference(elements: list[dict], pays: str) -> pd.DataFrame:
    lignes = []
    for element in elements:
        etiquettes = element.get("tags", {})
        position = element if "lat" in element else element.get("center")
        if "name" not in etiquettes or position is None:
            continue
        rue, numero = etiquettes.get("addr:street"), etiquettes.get("addr:housenumber")
        lignes.append(
            {
                "id_osm": f"{element['type']}/{element['id']}",
                "nom": etiquettes["name"],
                "type": TYPES_OSM.get(etiquettes.get("amenity"))
                or TYPES_OSM.get(etiquettes.get("healthcare"), "autre"),
                "pays": pays,
                "ville": etiquettes.get("addr:city"),
                "adresse": f"{numero} {rue}" if rue and numero else rue,
                "latitude": position["lat"],
                "longitude": position["lon"],
            }
        )
    return pd.DataFrame(lignes, columns=COLONNES_REFERENCE)


def vers_localites(elements: list[dict], pays: str) -> pd.DataFrame:
    lignes = [
        {
            "nom": element["tags"]["name"],
            "place": element["tags"]["place"],
            "pays": pays,
            "latitude": element["lat"],
            "longitude": element["lon"],
        }
        for element in elements
    ]
    return pd.DataFrame(lignes, columns=["nom", "place", "pays", "latitude", "longitude"])


def normaliser(texte: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sans_accents.lower()).split())


def classer(scores: list[float]) -> str:
    """Statut d'une correspondance d'après les scores décroissants des candidats."""
    if not scores or scores[0] < SEUIL_A_VERIFIER:
        return "aucun"
    suivant = scores[1] if len(scores) > 1 else 0
    if scores[0] >= SEUIL_ACCEPTE and scores[0] - suivant >= AVANCE_MINIMALE:
        return "accepte"
    return "a_verifier"


def rapprocher(a_completer: pd.DataFrame, reference: pd.DataFrame) -> pd.DataFrame:
    """Meilleure correspondance OSM de chaque ligne, avec son score et son statut."""
    noms = reference["nom"].map(normaliser)
    villes = reference["ville"].fillna("").map(normaliser)
    resultats = {}
    for index, ligne in a_completer.iterrows():
        retenus = pd.Series(True, index=reference.index)
        for champ in ("pays", "type"):
            if pd.notna(ligne[champ]):
                retenus &= reference[champ] == ligne[champ]
        if pd.notna(ligne["ville"]):
            meme_ville = retenus & (villes == normaliser(ligne["ville"]))
            if meme_ville.any():
                retenus = meme_ville
        choix = noms[retenus]
        meilleurs = process.extract(
            normaliser(ligne["nom"]), choix, scorer=fuzz.token_sort_ratio, limit=2
        )
        statut = classer([score for _, score, _ in meilleurs])
        resultats[index] = {"statut": statut, "score": meilleurs[0][1] if meilleurs else 0}
        if statut != "aucun":
            candidat = reference.loc[meilleurs[0][2]]
            resultats[index] |= candidat.drop(["id_osm", "nom"]).to_dict() | {
                "ref": f"osm:{candidat['id_osm']}",
                "nom_trouve": candidat["nom"],
            }
    return pd.DataFrame.from_dict(resultats, orient="index").reindex(columns=COLONNES_RESULTAT)


def main() -> None:
    for nom, requete, conversion in (
        ("osm_sante", REQUETE, vers_reference),
        ("osm_localites", REQUETE_LOCALITES, vers_localites),
    ):
        table = pd.concat(
            [conversion(telecharger(requete, pays), pays) for pays in ("SN", "CI")],
            ignore_index=True,
        )
        chemin = Path(f"data/interim/{nom}.parquet")
        table.to_parquet(chemin, index=False)
        print(f"{chemin} : {len(table)} lignes")


if __name__ == "__main__":
    main()
