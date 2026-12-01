import io

import geopandas as gpd
import numpy as np
import openpyxl
import pandas as pd
import pytest
import requests
from app.api.main import Fichiers, References, _geojson, app, fichiers, references
from fastapi.testclient import TestClient
from shapely.geometry import Polygon, box, shape

from prestataires.excel import lire_excel

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def client(tmp_path):
    osm = pd.DataFrame(
        [("node/1", "Pharmacie Mame Diarra", "pharmacie", "SN", None, "Rue 1", 14.7, -17.4)],
        columns=["id_osm", "nom", "type", "pays", "ville", "adresse", "latitude", "longitude"],
    )
    limites = gpd.GeoDataFrame(
        {
            "pays": ["SN", "SN"],
            "code": ["SN0101", "SN0102"],
            "departement": ["Dakar", "Rufisque"],
            "district": [None, None],
            "region": ["Dakar", "Dakar"],
            "niveau": ["departement", "departement"],
            "population": [1_000_000.0, 500_000.0],
        },
        geometry=[box(-17.6, 14.6, -17.2, 14.9), box(-17.2, 14.6, -17.0, 14.9)],
        crs="EPSG:4326",
    )
    localites = pd.DataFrame(
        [("Dakar", "city", "SN", 14.7, -17.4)],
        columns=["nom", "place", "pays", "latitude", "longitude"],
    )
    gemini = lambda lot: [  # noqa: E731
        {"ligne": c["ligne"], "decision": "meme", "certitude": 0.95, "raison": "r"} for c in lot
    ]
    app.dependency_overrides[references] = lambda: References(
        osm,
        limites,
        localites,
        lambda texte, pays, centre=None: [],
        tmp_path / "cache.json",
        gemini,
        tmp_path / "arbitre.json",
        lambda lot: [
            {"ligne": c["ligne"], "decision": "decalee", "candidat": 0, "raison": "r"} for c in lot
        ],
        tmp_path / "verif_google.json",
        tmp_path / "verif_gemini.json",
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def fichier(*lignes) -> dict:
    tampon = io.BytesIO()
    pd.DataFrame(lignes).to_excel(tampon, sheet_name="prestataires", index=False)
    return {"fichier": ("import.xlsx", tampon.getvalue(), XLSX)}


def cartographier(client, *lignes):
    return client.post("/api/cartographies", files=fichier(*lignes))


def geocoder(client, *lignes, plafond=200, osm=True, google=True):
    parametres = f"plafond={plafond}&osm={str(osm).lower()}&google={str(google).lower()}"
    return client.post(f"/api/geocodages?{parametres}", files=fichier(*lignes))


AVEC_COORDONNEES = (
    {"Nom": "Pharmacie A", "Type": "Pharmacie", "Latitude": 14.7, "Longitude": -17.4},
    {"Nom": "Hôpital B", "Type": "Hôpital", "Latitude": 14.75, "Longitude": -17.45},
)


def test_modele_telecharge(client):
    reponse = client.get("/api/modele")
    assert reponse.status_code == 200
    assert reponse.headers["content-type"] == XLSX
    assert "prestataires" in openpyxl.load_workbook(io.BytesIO(reponse.content)).sheetnames


def test_configuration(client):
    assert client.get("/api/configuration").json() == {"google": True, "gemini": True}


@pytest.mark.parametrize("envoyer", [cartographier, geocoder])
def test_fichier_avec_erreurs(client, envoyer):
    reponse = envoyer(client, {"Nom": "A", "Type": "Hopital"})
    assert reponse.status_code == 422
    assert reponse.json()["erreurs"][0] | {"valeur": None} == {
        "ligne": 2,
        "colonne": "Type",
        "valeur": None,
        "regle": "valeur hors liste",
    }


@pytest.mark.parametrize("envoyer", [cartographier, geocoder])
def test_fichier_sans_colonne_nom(client, envoyer):
    reponse = envoyer(client, {"Ville": "Dakar"})
    assert reponse.status_code == 422
    assert "Nom" in reponse.json()["erreurs"][0]["regle"]


def test_cartographie_ne_geocode_pas(client):
    etat = cartographier(client, AVEC_COORDONNEES[0], {"Nom": "Pharmacie Mame Diarra"}).json()
    assert [p["ligne"] for p in etat["prestataires"]] == [2]
    assert etat["prestataires"][0]["region"] == "Dakar"
    assert [i["ligne"] for i in etat["non_trouves"]] == [3]
    assert etat["hors_zone"] == []


def test_cartographie_inconnue(client):
    assert client.get("/api/cartographies/inconnue").status_code == 404


def test_couverture_par_departement(client):
    identifiant = cartographier(client, *AVEC_COORDONNEES).json()["id"]
    proprietes = {
        f["properties"]["code"]: f["properties"]
        for f in client.get(f"/api/cartographies/{identifiant}/couverture").json()["features"]
    }
    assert proprietes["SN0101"]["prestataires"] == 2
    assert len(proprietes["SN0101"]["lignes"]) == 2
    assert proprietes["SN0101"]["habitants_par_prestataire"] == 500_000
    assert proprietes["SN0102"]["prestataires"] == 0
    assert proprietes["SN0102"]["habitants_par_prestataire"] is None
    assert proprietes["SN0102"]["rang"] == 1


def test_couverture_par_type(client):
    identifiant = cartographier(client, *AVEC_COORDONNEES).json()["id"]
    reponse = client.get(f"/api/cartographies/{identifiant}/couverture?type=hopital").json()
    dakar = next(f for f in reponse["features"] if f["properties"]["code"] == "SN0101")
    assert dakar["properties"]["prestataires"] == 1


def test_couverture_par_region(client):
    identifiant = cartographier(client, *AVEC_COORDONNEES).json()["id"]
    reponse = client.get(f"/api/cartographies/{identifiant}/couverture?niveau=region").json()
    (dakar,) = [f["properties"] for f in reponse["features"]]
    assert dakar["niveau"] == "region"
    assert dakar["population"] == 1_500_000
    assert dakar["habitants_par_prestataire"] == 750_000
    assert reponse["bornes"] == [750_000]


def test_geocodage(client):
    reponse = geocoder(
        client,
        {"Nom": "Pharmacie Mame Diarra"},
        {"Nom": "Pharmacie Mame Diara Fall"},
        {"Nom": "Clinique X"},
    )
    assert reponse.status_code == 200
    etat = reponse.json()
    assert [p["ligne"] for p in etat["prestataires"]] == [2]
    assert etat["prestataires"][0]["region"] == "Dakar"
    assert [a["ligne"] for a in etat["a_verifier"]] == [3]
    assert [i["ligne"] for i in etat["incomplets"]] == [3, 4]
    assert [i["ligne"] for i in etat["non_trouves"]] == [4]


def test_geocodage_sans_osm(client):
    etat = geocoder(client, {"Nom": "Pharmacie Mame Diarra"}, osm=False).json()
    assert etat["prestataires"] == []


def test_plafond_google_depasse(client):
    reponse = geocoder(client, {"Nom": "Clinique X"}, plafond=0)
    assert reponse.status_code == 409
    assert reponse.json() == {"appels": 1, "plafond": 0}


def test_google_decoche_pas_de_plafond(client):
    assert geocoder(client, {"Nom": "Clinique X"}, plafond=0, google=False).status_code == 200


def test_confirmer_puis_etat(client):
    identifiant = geocoder(client, {"Nom": "Pharmacie Mame Diara Fall"}).json()["id"]
    reponse = client.post(
        f"/api/geocodages/{identifiant}/decisions", json={"ligne": 2, "confirme": True}
    )
    assert reponse.status_code == 200
    assert [p["ligne"] for p in reponse.json()["prestataires"]] == [2]
    assert client.get(f"/api/geocodages/{identifiant}").json()["a_verifier"] == []


def test_decision_sur_une_ligne_inconnue(client):
    identifiant = geocoder(client, {"Nom": "Pharmacie Mame Diarra"}).json()["id"]
    reponse = client.post(
        f"/api/geocodages/{identifiant}/decisions", json={"ligne": 9, "confirme": True}
    )
    assert reponse.status_code == 404


def test_geocodage_inconnu(client):
    assert client.get("/api/geocodages/inconnu").status_code == 404


def test_export_relu(client):
    lignes = ({"Nom": "Pharmacie Mame Diarra"}, {"Nom": "Clinique X"})
    identifiant = geocoder(client, *lignes).json()["id"]
    reponse = client.get(f"/api/geocodages/{identifiant}/export")
    assert reponse.headers["content-type"] == XLSX
    relu = lire_excel(io.BytesIO(reponse.content))
    assert relu["nom"].tolist() == ["Pharmacie Mame Diarra", "Clinique X"]
    assert (relu.loc[2, "latitude"], relu.loc[2, "ville"]) == (14.7, "Dakar")


def test_geocodage_vers_cartographie(client):
    lignes = ({"Nom": "Pharmacie Mame Diarra"}, {"Nom": "Clinique X"})
    identifiant = geocoder(client, *lignes).json()["id"]
    etat = client.post(f"/api/geocodages/{identifiant}/cartographie").json()
    assert [p["ligne"] for p in etat["prestataires"]] == [2]
    assert [i["ligne"] for i in etat["incomplets"]] == [3]
    assert client.get(f"/api/cartographies/{etat['id']}").status_code == 200


def test_departements_en_geojson(client):
    departements = client.get("/api/departements").json()
    assert departements["type"] == "FeatureCollection"
    assert departements["features"][0]["properties"]["departement"] == "Dakar"


def test_libelles(client):
    libelles = client.get("/api/libelles").json()
    assert libelles["types"]["hopital"] == "Hôpital"
    assert libelles["pays"] == {"SN": "Sénégal", "CI": "Côte d'Ivoire"}
    assert libelles["sources"]["centre_ville"] == "Centre de la ville"
    assert libelles["controles"]["concordant"] == "OSM et Google concordent"
    assert libelles["bornes_habitants"] == [25_000, 50_000, 100_000, 250_000]


def test_arbitrage_puis_application(client):
    identifiant = geocoder(client, {"Nom": "Pharmacie Mame Diara Fall"}).json()["id"]
    etat = client.post(f"/api/geocodages/{identifiant}/arbitrage").json()
    assert etat["suggestions"] == [
        {"ligne": 2, "decision": "meme", "certitude": 0.95, "raison": "r"}
    ]
    assert etat["suggestions_sures"] == 1
    etat = client.post(f"/api/geocodages/{identifiant}/arbitrage/appliquer").json()
    assert etat["a_verifier"] == []
    assert [p["ligne"] for p in etat["prestataires"]] == [2]
    assert etat["suggestions"] == []


def test_application_sans_arbitrage(client):
    identifiant = geocoder(client, {"Nom": "Pharmacie Mame Diara Fall"}).json()["id"]
    reponse = client.post(f"/api/geocodages/{identifiant}/arbitrage/appliquer")
    assert reponse.status_code == 409


def test_analytique_d_une_cartographie(client):
    identifiant = cartographier(client, *AVEC_COORDONNEES).json()["id"]
    a = client.get(f"/api/cartographies/{identifiant}/analytique").json()
    assert a["reseau"]["par_pays"] == {"SN": 2}
    assert a["couverture"]["sans_prestataire"] == 1
    assert a["qualite"]["par_source"] == {"excel": 2}
    assert a["ia"] is None


def test_analytique_avec_activite_ia(client):
    identifiant = geocoder(client, {"Nom": "Pharmacie Mame Diara Fall"}).json()["id"]
    client.post(f"/api/geocodages/{identifiant}/arbitrage")
    client.post(f"/api/geocodages/{identifiant}/arbitrage/appliquer")
    carto = client.post(f"/api/geocodages/{identifiant}/cartographie").json()["id"]
    ia = client.get(f"/api/cartographies/{carto}/analytique").json()["ia"]
    assert ia == {
        "lignes_google": 1,
        "a_verifier_initial": 1,
        "decisions_manuelles": 0,
        "suggestions_demandees": 1,
        "suggestions_appliquees": 1,
        "a_verifier_restant": 0,
    }


@pytest.fixture
def fichiers_temporaires(client, tmp_path, monkeypatch):
    for variable in ("GOOGLE_MAPS_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(variable, raising=False)
    app.dependency_overrides[fichiers] = lambda: Fichiers(tmp_path / ".env", tmp_path / "r.json")
    return tmp_path


def test_reglages_par_defaut(client, fichiers_temporaires):
    reponse = client.get("/api/reglages").json()
    assert reponse["cles"] == {"google": None, "gemini": None}
    assert reponse["reglages"]["plafond"] == 200


def test_cle_ecrite_dans_env_et_masquee(client, fichiers_temporaires):
    reponse = client.put("/api/reglages/cles/gemini", json={"valeur": "secret1a2b"}).json()
    assert reponse["cles"]["gemini"] == "••••1a2b"
    assert "secret1a2b" not in str(reponse)
    assert (fichiers_temporaires / ".env").read_text() == "GEMINI_API_KEY=secret1a2b\n"


def test_cle_invalide_refusee(client, fichiers_temporaires):
    assert client.put("/api/reglages/cles/gemini", json={"valeur": "a b"}).status_code == 422


def test_service_inconnu(client, fichiers_temporaires):
    assert client.put("/api/reglages/cles/autre", json={"valeur": "x"}).status_code == 404


def test_reglages_enregistres(client, fichiers_temporaires):
    corps = {"osm": True, "google": False, "plafond": 50, "modele_gemini": "gemini-x"}
    assert client.put("/api/reglages", json=corps).json()["reglages"] == corps
    assert client.get("/api/reglages").json()["reglages"] == corps


def test_test_sans_cle(client, fichiers_temporaires):
    assert client.post("/api/reglages/cles/google/test").json() == {
        "ok": False,
        "message": "clé absente",
    }


def test_verification_des_positions(client):
    lignes = (
        {
            "Nom": "Pharmacie Mame Diarra",
            "Type": "Pharmacie",
            "Latitude": 14.7005,
            "Longitude": -17.4,
        },
        {
            "Nom": "Pharmacie Mame Diarra",
            "Type": "Pharmacie",
            "Latitude": 14.72,
            "Longitude": -17.4,
        },
        {"Nom": "Clinique Inconnue", "Type": "Clinique", "Latitude": 14.75, "Longitude": -17.45},
    )
    identifiant = cartographier(client, *lignes).json()["id"]
    etat = client.post(f"/api/cartographies/{identifiant}/verification").json()
    statuts = {x["ligne"]: x["statut"] for x in etat["lignes"]}
    assert statuts == {2: "verifiee", 3: "decalee", 4: "non_confirmee"}
    assert etat["comptes"] == {"verifiee": 1, "decalee": 1, "non_confirmee": 1}

    etat = client.post(
        f"/api/cartographies/{identifiant}/verification/accepter", json={"ligne": 3}
    ).json()
    corrigee = next(x for x in etat["lignes"] if x["ligne"] == 3)
    assert (corrigee["statut"], corrigee["latitude"]) == ("corrigee", 14.7)
    carte = client.get(f"/api/cartographies/{identifiant}").json()
    assert next(p for p in carte["prestataires"] if p["ligne"] == 3)["source_coordonnees"] == "osm"

    export = client.get(f"/api/cartographies/{identifiant}/verification/export")
    assert "Vérification" in [
        c.value for c in openpyxl.load_workbook(io.BytesIO(export.content))["prestataires"][1]
    ]


def test_accepter_sans_proposition(client):
    identifiant = cartographier(client, *AVEC_COORDONNEES).json()["id"]
    client.post(f"/api/cartographies/{identifiant}/verification")
    reponse = client.post(
        f"/api/cartographies/{identifiant}/verification/accepter", json={"ligne": 2}
    )
    assert reponse.status_code == 404


def test_verification_absente(client):
    identifiant = cartographier(client, *AVEC_COORDONNEES).json()["id"]
    assert client.get(f"/api/cartographies/{identifiant}/verification").status_code == 409


def test_refus_de_google_explique(client, tmp_path):
    def google_refuse(texte, pays, centre=None):
        reponse = requests.Response()
        reponse.status_code = 401
        raise requests.HTTPError("401 Client Error", response=reponse)

    refs = app.dependency_overrides[references]()
    refs.google = google_refuse
    app.dependency_overrides[references] = lambda: refs
    identifiant = cartographier(client, *AVEC_COORDONNEES).json()["id"]
    reponse = client.post(f"/api/cartographies/{identifiant}/verification")
    assert reponse.status_code == 502
    assert "Places API (New)" in reponse.json()["detail"]
    geocodage = geocoder(client, {"Nom": "Clinique X"})
    assert geocodage.status_code == 502


def test_zones_simplifiees_sans_trou_entre_voisines():
    aleatoire = np.random.default_rng(0)
    frontiere = [(1 + 0.02 * aleatoire.standard_normal(), i / 200) for i in range(201)]
    gauche = Polygon([(0, 1), (0, 0), *frontiere])
    droite = Polygon([(2, 0), (2, 1), *reversed(frontiere)])
    zones = gpd.GeoDataFrame({"code": ["A", "B"]}, geometry=[gauche, droite], crs="EPSG:4326")
    a, b = (shape(f["geometry"]) for f in _geojson(zones)["features"])
    assert a.union(b).area == pytest.approx(2.0, abs=1e-9)
    assert a.intersection(b).area == pytest.approx(0.0, abs=1e-9)
