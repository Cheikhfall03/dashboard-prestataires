import datetime as dt

import pandas as pd
import pytest

from prestataires.google import PlafondDepasse
from prestataires.verification import (
    accepter,
    arbitrer_positions,
    candidats_google,
    candidats_osm,
    rapport,
    statuer,
)

# 0,001 degré de latitude vaut environ 111 m.
POINT = (14.7000, -17.4000)


def lignes(*elements) -> pd.DataFrame:
    df = pd.DataFrame(
        [
            {
                "nom": e.get("nom", "Pharmacie Mame Diarra"),
                "type": "pharmacie",
                "ville": "Dakar",
                "latitude": e.get("latitude", POINT[0]),
                "longitude": e.get("longitude", POINT[1]),
                "source_coordonnees": "excel",
                "confiance_coordonnees": 0.5,
                "ref_coordonnees": None,
            }
            for e in elements
        ]
    )
    df.index = df.index + 2
    return df


def candidat(ligne, source, latitude, score=100.0, nom="Pharmacie Mame Diarra") -> dict:
    return {
        "ligne": ligne,
        "source": source,
        "ref": f"{source}:{ligne}-{latitude}",
        "nom": nom,
        "score": score,
        "latitude": latitude,
        "longitude": POINT[1],
    }


def candidats(*elements) -> pd.DataFrame:
    colonnes = ["ligne", "source", "ref", "nom", "score", "latitude", "longitude"]
    return pd.DataFrame(list(elements), columns=colonnes).set_index("ligne")


def test_candidats_osm_dans_le_rayon_et_de_nom_proche():
    reference = pd.DataFrame(
        [
            ("node/1", "Pharmacie Mame Diarra", 14.701, -17.4),
            ("node/2", "Pharmacie Mame Diarra", 14.80, -17.4),
            ("node/3", "Clinique Les Mamelles", 14.701, -17.4),
        ],
        columns=["id_osm", "nom", "latitude", "longitude"],
    )
    c = candidats_osm(lignes({}), reference)
    assert c["ref"].tolist() == ["osm:node/1"]
    assert c.loc[2, "score"] == 100


def test_statut_verifiee():
    s = statuer(lignes({}), candidats(candidat(2, "osm", 14.7009))).loc[2]
    assert (s["statut"], s["source"]) == ("verifiee", "osm")
    assert s["distance_km"] == pytest.approx(0.1, abs=0.01)


def test_statut_decalee_avec_position_proposee():
    s = statuer(lignes({}), candidats(candidat(2, "google", 14.7200))).loc[2]
    assert (s["statut"], s["latitude"]) == ("decalee", 14.72)
    assert s["distance_km"] == pytest.approx(2.2, abs=0.05)


def test_statut_douteuse_si_nom_proche_seulement():
    s = statuer(lignes({}), candidats(candidat(2, "osm", 14.7001, score=82.0))).loc[2]
    assert s["statut"] == "douteuse"


def test_statut_douteuse_si_sources_sures_en_desaccord():
    s = statuer(
        lignes({}),
        candidats(candidat(2, "osm", 14.7200), candidat(2, "google", 14.7400)),
    ).loc[2]
    assert s["statut"] == "douteuse"


def test_decalee_si_sources_sures_d_accord():
    s = statuer(
        lignes({}),
        candidats(candidat(2, "osm", 14.7200), candidat(2, "google", 14.7205, score=95.0)),
    ).loc[2]
    assert (s["statut"], s["source"]) == ("decalee", "osm")


def test_statut_non_confirmee():
    s = statuer(lignes({}), candidats(candidat(3, "osm", 14.7))).loc[2]
    assert s["statut"] == "non_confirmee"
    assert pd.isna(s["latitude"])


def test_lignes_sans_coordonnees_ignorees():
    assert statuer(lignes({"latitude": None, "longitude": None}), candidats()).empty


class FausseApi:
    def __init__(self, lieux):
        self.lieux, self.appels = lieux, []

    def __call__(self, texte, pays, centre=None):
        self.appels.append((texte, centre))
        return self.lieux


def lieu(latitude=14.7009):
    return {
        "id": "abc",
        "displayName": {"text": "Pharmacie Mame Diarra"},
        "formattedAddress": "Dakar",
        "location": {"latitude": latitude, "longitude": POINT[1]},
        "types": ["pharmacy"],
    }


def test_candidats_google_centres_sur_le_point(tmp_path):
    api = FausseApi([lieu()])
    c = candidats_google(lignes({}), api, tmp_path / "c.json", 10, dt.date(2026, 11, 17))
    assert api.appels == [("Pharmacie Mame Diarra, Dakar", POINT)]
    assert (c.loc[2, "ref"], c.loc[2, "score"]) == ("google:abc", 100)


def test_candidats_google_cache_et_plafond(tmp_path):
    api = FausseApi([lieu()])
    candidats_google(lignes({}), api, tmp_path / "c.json", 10, dt.date(2026, 11, 17))
    candidats_google(lignes({}), api, tmp_path / "c.json", 0, dt.date(2026, 11, 17))
    assert len(api.appels) == 1
    with pytest.raises(PlafondDepasse):
        candidats_google(
            lignes({"nom": "Autre"}), api, tmp_path / "c.json", 0, dt.date(2026, 11, 17)
        )


def test_gemini_tranche_un_cas_douteux(tmp_path):
    saisies = lignes({})
    c = candidats(candidat(2, "osm", 14.7200, score=82.0))
    modele = lambda lot: [  # noqa: E731
        {"ligne": 2, "decision": "decalee", "candidat": 0, "raison": "même pharmacie"}
    ]
    s = arbitrer_positions(saisies, statuer(saisies, c), c, modele, tmp_path / "g.json").loc[2]
    assert (s["statut"], s["latitude"], s["raison"]) == ("decalee", 14.72, "même pharmacie")


def test_gemini_candidat_invalide_ignore(tmp_path):
    saisies = lignes({})
    c = candidats(candidat(2, "osm", 14.7200, score=82.0))
    modele = lambda lot: [  # noqa: E731
        {"ligne": 2, "decision": "decalee", "candidat": 5, "raison": "r"}
    ]
    assert arbitrer_positions(saisies, statuer(saisies, c), c, modele, tmp_path / "g.json").loc[
        2, "statut"
    ] == ("douteuse")


def test_accepter_une_position_proposee():
    saisies = lignes({})
    s = statuer(saisies, candidats(candidat(2, "google", 14.7200)))
    nouvelles_lignes, nouveaux_statuts = accepter(saisies, s, 2)
    ligne = nouvelles_lignes.loc[2]
    assert (ligne["latitude"], ligne["source_coordonnees"]) == (14.72, "google")
    assert ligne["ref_coordonnees"] == "google:2-14.72"
    assert nouveaux_statuts.loc[2, "statut"] == "corrigee"
    assert pd.isna(ligne["ville"])


def test_rapport_saisie_et_verdict():
    saisies = lignes({})
    r = rapport(saisies, statuer(saisies, candidats(candidat(2, "google", 14.7200)))).loc[2]
    assert (r["latitude"], r["latitude_proposee"], r["statut"]) == (14.7, 14.72, "decalee")
