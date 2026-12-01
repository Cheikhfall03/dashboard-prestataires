import datetime as dt

import pandas as pd
import pytest

from prestataires.google import PlafondDepasse, rechercher, requete, vers_candidats

AUJOURDHUI = dt.date(2026, 11, 16)


def lieu(nom="Pharmacie Mame Diarra", identifiant="abc", types=("pharmacy", "health")) -> dict:
    return {
        "id": identifiant,
        "displayName": {"text": nom, "languageCode": "fr"},
        "formattedAddress": "Rue 1, Dakar, Sénégal",
        "location": {"latitude": 14.7, "longitude": -17.4},
        "types": list(types),
    }


def a_completer(*lignes) -> pd.DataFrame:
    df = pd.DataFrame([dict.fromkeys(["nom", "type", "pays", "ville"]) | ligne for ligne in lignes])
    df.index = df.index + 2
    return df


class FausseApi:
    def __init__(self, reponses: dict[str, list[dict]]):
        self.reponses = reponses
        self.appels = []

    def __call__(self, texte: str, pays: str | None) -> list[dict]:
        self.appels.append((texte, pays))
        return self.reponses.get(texte, [])


def lancer(df, api, tmp_path, plafond=200, aujourdhui=AUJOURDHUI):
    return rechercher(df, api, tmp_path / "cache.json", plafond, aujourdhui)


def test_requete_avec_ville_et_pays():
    ligne = pd.Series({"nom": "Pharmacie A", "ville": "Thiès", "pays": "SN"})
    assert requete(ligne) == "Pharmacie A, Thiès, Sénégal"


def test_requete_nom_seul():
    assert requete(pd.Series({"nom": "Pharmacie A", "ville": None, "pays": None})) == "Pharmacie A"


def test_candidat_google():
    candidat = vers_candidats([lieu()]).iloc[0]
    assert (candidat["ref"], candidat["nom"], candidat["type"]) == (
        "google:abc",
        "Pharmacie Mame Diarra",
        "pharmacie",
    )
    assert (candidat["latitude"], candidat["longitude"]) == (14.7, -17.4)
    assert candidat["adresse"] == "Rue 1, Dakar, Sénégal"


@pytest.mark.parametrize(
    ("types", "attendu"),
    [(["hospital"], "hopital"), (["dentist", "health"], "cabinet_dentaire"), (["store"], None)],
)
def test_type_google(types, attendu):
    assert vers_candidats([lieu(types=types)]).iloc[0]["type"] == attendu


def test_nom_retrouve_accepte(tmp_path):
    api = FausseApi({"Pharmacie Mame Diarra": [lieu()]})
    ligne = lancer(a_completer({"nom": "Pharmacie Mame Diarra"}), api, tmp_path).loc[2]
    assert (ligne["statut"], ligne["ref"], ligne["latitude"]) == ("accepte", "google:abc", 14.7)
    assert ligne["date"] == "2026-11-16"


def test_nom_different_a_verifier(tmp_path):
    api = FausseApi({"Pharmacie Mame Diara Fall": [lieu()]})
    ligne = lancer(a_completer({"nom": "Pharmacie Mame Diara Fall"}), api, tmp_path).loc[2]
    assert ligne["statut"] == "a_verifier"


def test_aucun_resultat(tmp_path):
    ligne = lancer(a_completer({"nom": "Inconnue"}), FausseApi({}), tmp_path).loc[2]
    assert ligne["statut"] == "aucun"


def test_pays_transmis_a_l_api(tmp_path):
    api = FausseApi({})
    lancer(a_completer({"nom": "A", "pays": "CI"}), api, tmp_path)
    assert api.appels == [("A, Côte d'Ivoire", "CI")]


def test_cache_evite_un_second_appel(tmp_path):
    api = FausseApi({"Pharmacie Mame Diarra": [lieu()]})
    df = a_completer({"nom": "Pharmacie Mame Diarra"})
    lancer(df, api, tmp_path)
    ligne = lancer(df, api, tmp_path, aujourdhui=dt.date(2026, 12, 1)).loc[2]
    assert len(api.appels) == 1
    assert ligne["date"] == "2026-11-16"


def test_meme_requete_appelee_une_fois(tmp_path):
    api = FausseApi({})
    lancer(a_completer({"nom": "A"}, {"nom": "A"}), api, tmp_path)
    assert len(api.appels) == 1


def test_plafond_depasse_rien_envoye(tmp_path):
    api = FausseApi({})
    with pytest.raises(PlafondDepasse) as erreur:
        lancer(a_completer({"nom": "A"}, {"nom": "B"}, {"nom": "C"}), api, tmp_path, plafond=2)
    assert erreur.value.appels == 3
    assert api.appels == []


def test_requetes_en_cache_hors_plafond(tmp_path):
    api = FausseApi({})
    lancer(a_completer({"nom": "A"}, {"nom": "B"}), api, tmp_path)
    lancer(a_completer({"nom": "A"}, {"nom": "B"}, {"nom": "C"}), api, tmp_path, plafond=1)
    assert len(api.appels) == 3
