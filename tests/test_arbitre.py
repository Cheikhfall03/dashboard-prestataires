import pandas as pd
import pytest

from prestataires.arbitre import TAILLE_LOT, arbitrer, preparer, sures
from prestataires.geocodage import COLONNES_A_VERIFIER, Geocodage


def resultat(*cas) -> Geocodage:
    lignes = pd.DataFrame(
        [{"nom": c["nom"], "type": c.get("type"), "ville": c.get("ville")} for c in cas],
        index=[c["ligne"] for c in cas],
    )
    a_verifier = pd.DataFrame(
        [
            {
                "source": "osm",
                "nom": c["nom"],
                "nom_trouve": c["nom_trouve"],
                "ref": "osm:node/1",
                "score": 85.0,
                "type": "hopital",
                "ville": "Abidjan",
                "pays": "CI",
                "adresse": None,
                "latitude": 5.3,
                "longitude": -4.0,
                "date": "2026-11-17",
            }
            for c in cas
        ],
        index=[c["ligne"] for c in cas],
        columns=COLONNES_A_VERIFIER,
    )
    return Geocodage(lignes, a_verifier)


CAS = {
    "ligne": 4,
    "nom": "HMA Centre",
    "type": "hopital",
    "nom_trouve": "Hôpital Militaire d'Abidjan HMA",
}


class FauxModele:
    def __init__(self, decision="meme", certitude=0.95):
        self.decision, self.certitude = decision, certitude
        self.lots: list[list[dict]] = []

    def __call__(self, lot: list[dict]) -> list[dict]:
        self.lots.append(lot)
        return [
            {
                "ligne": c["ligne"],
                "decision": self.decision,
                "certitude": self.certitude,
                "raison": "r",
            }
            for c in lot
        ]


def test_preparer_sans_coordonnees_ni_identifiants():
    cas = preparer(resultat(CAS))
    assert cas == [
        {
            "ligne": 4,
            "saisi": {"nom": "HMA Centre", "type": "hopital", "ville": None},
            "candidat": {
                "nom": "Hôpital Militaire d'Abidjan HMA",
                "type": "hopital",
                "ville": "Abidjan",
                "adresse": None,
                "source": "osm",
            },
        }
    ]


def test_suggestion_par_ligne(tmp_path):
    suggestions = arbitrer(resultat(CAS), FauxModele(), tmp_path / "cache.json")
    assert suggestions.loc[4].to_dict() == {"decision": "meme", "certitude": 0.95, "raison": "r"}


def test_cache_evite_un_second_appel(tmp_path):
    modele = FauxModele()
    arbitrer(resultat(CAS), modele, tmp_path / "cache.json")
    arbitrer(resultat(CAS), modele, tmp_path / "cache.json")
    assert len(modele.lots) == 1


def test_meme_contenu_sur_une_autre_ligne_vient_du_cache(tmp_path):
    modele = FauxModele()
    arbitrer(resultat(CAS), modele, tmp_path / "cache.json")
    suggestions = arbitrer(resultat(CAS | {"ligne": 9}), modele, tmp_path / "cache.json")
    assert len(modele.lots) == 1
    assert suggestions.index.tolist() == [9]


def test_lots_de_taille_bornee(tmp_path):
    cas = [CAS | {"ligne": i, "nom": f"Structure {i}"} for i in range(TAILLE_LOT + 3)]
    modele = FauxModele()
    arbitrer(resultat(*cas), modele, tmp_path / "cache.json")
    assert [len(lot) for lot in modele.lots] == [TAILLE_LOT, 3]


@pytest.mark.parametrize(
    "reponse",
    [
        {"ligne": 4, "decision": "peut-etre", "certitude": 0.9, "raison": "r"},
        {"ligne": 4, "decision": "meme", "certitude": 1.4, "raison": "r"},
        {"ligne": 99, "decision": "meme", "certitude": 0.9, "raison": "r"},
    ],
)
def test_reponse_invalide_ou_hors_lot_ignoree(tmp_path, reponse):
    suggestions = arbitrer(resultat(CAS), lambda lot: [reponse], tmp_path / "cache.json")
    assert suggestions.empty


def test_sans_cas_aucun_appel(tmp_path):
    modele = FauxModele()
    assert arbitrer(resultat(), modele, tmp_path / "cache.json").empty
    assert modele.lots == []


def test_sures_selon_le_seuil():
    suggestions = pd.DataFrame(
        {
            "decision": ["meme", "different", "meme", "incertain"],
            "certitude": [0.95, 0.92, 0.80, 0.99],
            "raison": ["r"] * 4,
        },
        index=[2, 3, 4, 5],
    )
    assert sures(suggestions, 0.9) == [(2, True), (3, False)]
