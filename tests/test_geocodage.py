import datetime as dt

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box

from prestataires.geocodage import cartographier, decider, geocoder

LIMITES = gpd.GeoDataFrame(
    {"pays": ["SN"], "region": ["Dakar"]},
    geometry=[box(-17.6, 14.6, -17.2, 14.9)],
    crs="EPSG:4326",
)
LOCALITES = pd.DataFrame(
    [("Dakar", "city", "SN", 14.7, -17.4)],
    columns=["nom", "place", "pays", "latitude", "longitude"],
)


def reference(*lignes) -> pd.DataFrame:
    base = {
        "id_osm": "node/1",
        "nom": "Pharmacie Mame Diarra",
        "type": "pharmacie",
        "pays": "SN",
        "ville": None,
        "adresse": "Rue 1",
        "latitude": 14.7,
        "longitude": -17.4,
    }
    return pd.DataFrame([base | ligne for ligne in lignes] or [base])


def a_completer(*lignes) -> pd.DataFrame:
    colonnes = ["nom", "type", "secteur", "pays", "region", "ville", "adresse"]
    colonnes += ["latitude", "longitude", "source_coordonnees", "confiance_coordonnees"]
    colonnes += ["ref_coordonnees", "date_coordonnees", "controle", "ecart_km"]
    df = pd.DataFrame([dict.fromkeys(colonnes) | ligne for ligne in lignes], columns=colonnes)
    df[["latitude", "longitude", "confiance_coordonnees"]] = df[
        ["latitude", "longitude", "confiance_coordonnees"]
    ].astype(float)
    df.index = df.index + 2
    return df


AUJOURDHUI = dt.date(2026, 11, 16)


def lancer(df, ref=None, google=None):
    ref = reference() if ref is None else ref
    return geocoder(df, ref, LIMITES, LOCALITES, google=google, aujourdhui=AUJOURDHUI)


class FauxGoogle:
    def __init__(self, statut="accepte", latitude=14.75, longitude=-17.45):
        self.statut, self.latitude, self.longitude = statut, latitude, longitude
        self.lignes = []

    def __call__(self, df: pd.DataFrame) -> pd.DataFrame:
        self.lignes += df.index.tolist()
        trouve = {
            "statut": self.statut,
            "score": 95.0,
            "ref": "google:abc",
            "nom_trouve": "Clinique Les Mamelles",
            "type": "clinique",
            "pays": None,
            "ville": None,
            "adresse": "Route de Ouakam",
            "latitude": self.latitude,
            "longitude": self.longitude,
            "date": "2026-11-01",
        }
        return pd.DataFrame([trouve] * len(df), index=df.index)


def test_nom_seul_retrouve_dans_osm():
    resultat = lancer(a_completer({"nom": "PHARMACIE MAME-DIARRA"}))
    p = resultat.prestataires.iloc[0]
    assert p["id"].startswith("excel-")
    assert (p["type"], p["secteur"], p["pays"]) == ("pharmacie", "inconnu", "SN")
    assert (p["region"], p["ville"], p["adresse"]) == ("Dakar", "Dakar", "Rue 1")
    assert (p["latitude"], p["longitude"]) == (14.7, -17.4)
    assert (p["source_coordonnees"], p["confiance_coordonnees"]) == ("osm", 1.0)
    assert resultat.a_verifier.empty and resultat.incomplets.empty


def test_coordonnees_saisies_gardees_sans_recherche():
    saisie = {
        "nom": "Pharmacie Mame Diarra",
        "latitude": 14.75,
        "longitude": -17.45,
        "source_coordonnees": "excel",
        "confiance_coordonnees": 0.5,
    }
    p = lancer(a_completer(saisie)).prestataires.iloc[0]
    assert (p["latitude"], p["source_coordonnees"]) == (14.75, "excel")
    assert (p["pays"], p["region"]) == ("SN", "Dakar")
    assert pd.isna(p["adresse"])


def test_champs_saisis_non_ecrases():
    p = lancer(
        a_completer({"nom": "Pharmacie Mame Diarra", "adresse": "Saisie", "secteur": "prive"})
    ).prestataires.iloc[0]
    assert (p["adresse"], p["secteur"]) == ("Saisie", "prive")


def test_correspondance_douteuse_a_verifier():
    resultat = lancer(a_completer({"nom": "Pharmacie Mame Diara Fall"}))
    ligne = resultat.a_verifier.loc[2]
    assert (ligne["nom"], ligne["nom_trouve"], ligne["ref"]) == (
        "Pharmacie Mame Diara Fall",
        "Pharmacie Mame Diarra",
        "osm:node/1",
    )
    assert 75 <= ligne["score"] < 90
    assert resultat.prestataires.empty
    assert resultat.incomplets.index.tolist() == [2]


def test_sans_correspondance_ni_pays_incomplet():
    resultat = lancer(a_completer({"nom": "Clinique Les Mamelles"}))
    assert resultat.prestataires.empty
    assert resultat.incomplets.index.tolist() == [2]


def test_sans_correspondance_avec_pays_garde_sans_coordonnees():
    p = lancer(a_completer({"nom": "Clinique Les Mamelles", "pays": "SN"})).prestataires.iloc[0]
    assert (p["type"], p["secteur"]) == ("autre", "inconnu")
    assert np.isnan(p["latitude"]) and pd.isna(p["source_coordonnees"])


def test_identifiant_stable():
    un = lancer(a_completer({"nom": "Pharmacie Mame Diarra"})).prestataires.iloc[0]["id"]
    deux = lancer(a_completer({"nom": " pharmacie  MAME DIARRA"})).prestataires.iloc[0]["id"]
    assert un == deux


def test_index_excel_conserve():
    resultat = lancer(a_completer({"nom": "Clinique X"}, {"nom": "Pharmacie Mame Diarra"}))
    assert resultat.prestataires.index.tolist() == [3]
    assert resultat.incomplets.index.tolist() == [2]


def test_osm_garde_sa_reference_et_la_date():
    p = lancer(a_completer({"nom": "Pharmacie Mame Diarra"})).prestataires.iloc[0]
    assert (p["ref_coordonnees"], p["date_coordonnees"]) == ("osm:node/1", "2026-11-16")


def test_google_interroge_pour_toutes_les_lignes():
    google = FauxGoogle()
    saisie = {"nom": "B", "latitude": 14.75, "longitude": -17.45, "source_coordonnees": "excel"}
    saisie["confiance_coordonnees"] = 0.5
    lancer(a_completer({"nom": "A"}, saisie), google=google)
    assert google.lignes == [2, 3]


def test_osm_et_google_concordants():
    google = FauxGoogle(latitude=14.7009, longitude=-17.4)
    p = lancer(a_completer({"nom": "Pharmacie Mame Diarra"}), google=google).prestataires.iloc[0]
    assert (p["latitude"], p["ref_coordonnees"], p["controle"]) == (
        14.7,
        "osm:node/1",
        "concordant",
    )
    assert p["ecart_km"] < 0.25


def test_osm_et_google_divergents_a_verifier():
    resultat = lancer(a_completer({"nom": "Pharmacie Mame Diarra"}), google=FauxGoogle())
    assert resultat.a_verifier.loc[2, "controle"] == "divergent"
    assert resultat.a_verifier.loc[2, "ecart_km"] > 1


def test_ecart_avec_les_coordonnees_du_fichier_signale():
    saisie = {"nom": "B", "latitude": 14.70, "longitude": -17.40, "source_coordonnees": "excel"}
    saisie["confiance_coordonnees"] = 0.5
    p = lancer(a_completer(saisie), google=FauxGoogle()).prestataires.iloc[0]
    assert (p["latitude"], p["controle"]) == (14.70, "ecart_fichier")
    assert p["ecart_km"] > 1


def test_google_accepte_complete_la_ligne():
    p = lancer(a_completer({"nom": "Clinique Les Mamelles"}), google=FauxGoogle()).prestataires
    ligne = p.iloc[0]
    assert (ligne["source_coordonnees"], ligne["ref_coordonnees"]) == ("google", "google:abc")
    assert (ligne["date_coordonnees"], ligne["confiance_coordonnees"]) == ("2026-11-01", 0.95)
    assert (ligne["type"], ligne["pays"], ligne["region"]) == ("clinique", "SN", "Dakar")


def test_google_hors_perimetre_ignore():
    resultat = lancer(
        a_completer({"nom": "Clinique Les Mamelles"}),
        google=FauxGoogle(latitude=48.85, longitude=2.35),
    )
    assert resultat.prestataires.empty
    assert resultat.a_verifier.empty
    assert resultat.incomplets.index.tolist() == [2]


def test_google_douteux_a_verifier():
    resultat = lancer(
        a_completer({"nom": "Clinique Les Mamelles"}), google=FauxGoogle(statut="a_verifier")
    )
    assert resultat.a_verifier.loc[2, ["source", "ref"]].tolist() == ["google", "google:abc"]


def test_centre_de_la_ville_en_dernier_recours():
    p = lancer(a_completer({"nom": "Clinique Les Mamelles", "ville": "dakar"})).prestataires
    ligne = p.iloc[0]
    assert (ligne["latitude"], ligne["longitude"]) == (14.7, -17.4)
    assert (ligne["source_coordonnees"], ligne["confiance_coordonnees"]) == ("centre_ville", 0.2)
    assert (ligne["pays"], ligne["region"], ligne["ville"]) == ("SN", "Dakar", "dakar")


def test_pas_de_centre_pour_une_ligne_a_verifier():
    resultat = lancer(a_completer({"nom": "Pharmacie Mame Diara Fall", "ville": "Dakar"}))
    assert resultat.prestataires.empty


def test_confirmer_une_correspondance_douteuse():
    resultat = lancer(a_completer({"nom": "Pharmacie Mame Diara Fall"}))
    apres = decider(resultat, 2, True, LIMITES, LOCALITES)
    ligne = apres.prestataires.loc[2]
    assert (ligne["latitude"], ligne["source_coordonnees"]) == (14.7, "osm")
    assert (ligne["ref_coordonnees"], ligne["date_coordonnees"]) == ("osm:node/1", "2026-11-16")
    assert (ligne["pays"], ligne["region"], ligne["type"]) == ("SN", "Dakar", "pharmacie")
    assert apres.a_verifier.empty and apres.incomplets.empty


def test_rejeter_une_correspondance_douteuse():
    resultat = lancer(a_completer({"nom": "Pharmacie Mame Diara Fall"}))
    apres = decider(resultat, 2, False, LIMITES, LOCALITES)
    assert apres.a_verifier.empty
    assert apres.incomplets.index.tolist() == [2]
    assert apres.incomplets.loc[2, ["latitude", "source_coordonnees"]].isna().all()


def test_homonymes_a_deux_endroits_ont_deux_identifiants():
    saisie = {"nom": "Pharmacie du Marché", "ville": "Dakar", "source_coordonnees": "excel"}
    saisie["confiance_coordonnees"] = 0.5
    p = lancer(
        a_completer(
            saisie | {"latitude": 14.70, "longitude": -17.40},
            saisie | {"latitude": 14.75, "longitude": -17.45},
        )
    ).prestataires
    assert p["id"].nunique() == 2


def test_lignes_identiques_numerotees():
    saisie = {"nom": "Pharmacie du Marché", "latitude": 14.70, "longitude": -17.40}
    saisie |= {"source_coordonnees": "excel", "confiance_coordonnees": 0.5}
    ids = lancer(a_completer(saisie, saisie)).prestataires["id"].tolist()
    assert ids[1] == f"{ids[0]}-2"


def test_cartographier_rattache_sans_rien_chercher():
    saisie = {"latitude": 14.75, "longitude": -17.45, "source_coordonnees": "excel"}
    saisie["confiance_coordonnees"] = 0.5
    resultat = cartographier(
        a_completer({"nom": "Clinique A"} | saisie, {"nom": "Pharmacie Mame Diarra"}),
        LIMITES,
        LOCALITES,
    )
    assert resultat.prestataires.loc[2, ["pays", "region", "ville"]].tolist() == [
        "SN",
        "Dakar",
        "Dakar",
    ]
    assert resultat.incomplets.index.tolist() == [3]
    assert resultat.a_verifier.empty


def test_non_trouves_sans_les_lignes_a_verifier():
    resultat = lancer(
        a_completer({"nom": "Pharmacie Mame Diara Fall"}, {"nom": "Clinique Les Mamelles"})
    )
    assert resultat.non_trouves.index.tolist() == [3]


def test_hors_zone():
    saisie = {"nom": "A", "latitude": 48.85, "longitude": 2.35, "source_coordonnees": "excel"}
    saisie["confiance_coordonnees"] = 0.5
    resultat = cartographier(a_completer(saisie, {"nom": "B"}), LIMITES, LOCALITES)
    assert resultat.hors_zone.index.tolist() == [2]
    assert resultat.non_trouves.index.tolist() == [3]


def test_sans_osm():
    resultat = geocoder(
        a_completer({"nom": "Pharmacie Mame Diarra"}),
        None,
        LIMITES,
        LOCALITES,
        google=None,
        aujourdhui=AUJOURDHUI,
    )
    assert resultat.non_trouves.index.tolist() == [2]
