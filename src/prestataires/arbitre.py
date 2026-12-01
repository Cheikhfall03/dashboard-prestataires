"""Arbitrage des cas « à vérifier » par Gemini (ADR-0021)."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field, ValidationError

from prestataires.geocodage import Geocodage

TAILLE_LOT = 25
SEUIL_SUR = 0.9
COLONNES = ["decision", "certitude", "raison"]
CONSIGNE = """Tu rapproches des structures de santé du Sénégal et de Côte d'Ivoire.
Pour chaque cas, dis si le candidat trouvé est la même structure que la saisie.
Tiens compte des abréviations (HMA, CHU, Pharm., PS pour poste de santé), des accents,
de l'ordre des mots, des mots ajoutés comme « Centre » ou une ville, et des fautes de frappe.
Deux structures du même nom générique (« Pharmacie du Marché ») dans des villes différentes
sont différentes. Un type incompatible (pharmacie contre hôpital) indique en général deux
structures différentes.
decision : « meme », « different » ou « incertain ». certitude : entre 0 et 1.
raison : 15 mots au plus, en français. Garde le numéro de ligne de chaque cas.

Cas :
"""


class Suggestion(BaseModel):
    ligne: int
    decision: Literal["meme", "different", "incertain"]
    certitude: float = Field(ge=0, le=1)
    raison: str


Modele = Callable[[list[dict]], list[dict]]


def preparer(resultat: Geocodage) -> list[dict]:
    """Ce qui part chez le modèle : ni coordonnées ni identifiants."""
    cas = []
    for ligne, candidat in resultat.a_verifier.iterrows():
        saisi = resultat.lignes.loc[ligne]
        cas.append(
            {
                "ligne": int(ligne),
                "saisi": {c: _valeur(saisi[c]) for c in ("nom", "type", "ville")},
                "candidat": {
                    "nom": candidat["nom_trouve"],
                    "type": _valeur(candidat["type"]),
                    "ville": _valeur(candidat["ville"]),
                    "adresse": _valeur(candidat["adresse"]),
                    "source": candidat["source"],
                },
            }
        )
    return cas


def _valeur(valeur):
    return None if pd.isna(valeur) else valeur


def _empreinte(cas: dict) -> str:
    contenu = json.dumps({k: v for k, v in cas.items() if k != "ligne"}, sort_keys=True)
    return hashlib.sha1(contenu.encode()).hexdigest()


def par_lots(
    cas: list[dict], modele: Modele, chemin_cache: Path, schema: type[BaseModel]
) -> dict[int, dict]:
    """Réponse validée par ligne, appels par lots de TAILLE_LOT, cache par contenu du cas."""
    cache = json.loads(chemin_cache.read_text()) if chemin_cache.exists() else {}
    nouveaux = [c for c in cas if _empreinte(c) not in cache]
    for debut in range(0, len(nouveaux), TAILLE_LOT):
        lot = nouveaux[debut : debut + TAILLE_LOT]
        par_ligne = {c["ligne"]: c for c in lot}
        for reponse in modele(lot):
            try:
                valide = schema.model_validate(reponse)
            except ValidationError:
                continue
            if valide.ligne in par_ligne:
                cache[_empreinte(par_ligne[valide.ligne])] = valide.model_dump(exclude={"ligne"})
    if nouveaux:
        chemin_cache.write_text(json.dumps(cache, ensure_ascii=False))
    return {c["ligne"]: cache[_empreinte(c)] for c in cas if _empreinte(c) in cache}


def arbitrer(resultat: Geocodage, modele: Modele, chemin_cache: Path) -> pd.DataFrame:
    """Une suggestion par ligne à vérifier ; une réponse invalide est ignorée."""
    trouves = par_lots(preparer(resultat), modele, chemin_cache, Suggestion)
    return pd.DataFrame.from_dict(trouves, orient="index", columns=COLONNES)


def sures(suggestions: pd.DataFrame, seuil: float) -> list[tuple[int, bool]]:
    """(ligne, confirme) des suggestions tranchées avec une certitude au moins égale au seuil."""
    tranchees = suggestions[
        suggestions["decision"].isin(["meme", "different"]) & (suggestions["certitude"] >= seuil)
    ]
    return [(int(ligne), decision == "meme") for ligne, decision in tranchees["decision"].items()]


def modele_gemini(
    cle: str, nom_modele: str, consigne: str = CONSIGNE, schema: type[BaseModel] = Suggestion
) -> Modele:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=cle)

    def appeler(lot: list[dict]) -> list[dict]:
        reponse = client.models.generate_content(
            model=nom_modele,
            contents=consigne + json.dumps(lot, ensure_ascii=False),
            config=types.GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                response_schema=list[schema],
            ),
        )
        return json.loads(reponse.text)

    return appeler
