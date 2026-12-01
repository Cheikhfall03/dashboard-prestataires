import pandas as pd
import pytest

from prestataires.osm import classer, normaliser, rapprocher, vers_localites, vers_reference


def element(nom="Pharmacie Alpha", **tags) -> dict:
    return {
        "type": "node",
        "id": 1,
        "lat": 14.69,
        "lon": -17.44,
        "tags": {"name": nom, "amenity": "pharmacy"} | tags,
    }


def test_noeud_en_reference():
    ligne = vers_reference([element()], "SN").iloc[0]
    assert ligne["id_osm"] == "node/1"
    assert (ligne["nom"], ligne["type"], ligne["pays"]) == ("Pharmacie Alpha", "pharmacie", "SN")
    assert (ligne["latitude"], ligne["longitude"]) == (14.69, -17.44)


def test_chemin_avec_centre():
    chemin = {
        "type": "way",
        "id": 7,
        "center": {"lat": 5.35, "lon": -4.0},
        "tags": {"name": "Hôpital Beta", "amenity": "hospital"},
    }
    ligne = vers_reference([chemin], "CI").iloc[0]
    assert (ligne["id_osm"], ligne["type"]) == ("way/7", "hopital")
    assert (ligne["latitude"], ligne["longitude"]) == (5.35, -4.0)


def test_sans_nom_ou_sans_position_ignore():
    sans_nom = element()
    del sans_nom["tags"]["name"]
    sans_position = {"type": "way", "id": 8, "tags": {"name": "X", "amenity": "clinic"}}
    assert vers_reference([sans_nom, sans_position], "SN").empty


def test_adresse_et_ville():
    ligne = vers_reference(
        [element(**{"addr:city": "Dakar", "addr:street": "Rue 1", "addr:housenumber": "12"})],
        "SN",
    ).iloc[0]
    assert (ligne["ville"], ligne["adresse"]) == ("Dakar", "12 Rue 1")


@pytest.mark.parametrize(
    ("tags", "attendu"),
    [
        ({"amenity": "doctors"}, "cabinet_medical"),
        ({"amenity": "dentist"}, "cabinet_dentaire"),
        ({"amenity": "clinic"}, "clinique"),
        ({"amenity": None, "healthcare": "laboratory"}, "laboratoire"),
        ({"amenity": None, "healthcare": "birthing_centre"}, "autre"),
    ],
)
def test_type_selon_les_etiquettes(tags, attendu):
    elt = element()
    elt["tags"] = {k: v for k, v in (elt["tags"] | tags).items() if v is not None}
    assert vers_reference([elt], "SN").iloc[0]["type"] == attendu


def test_normaliser():
    assert normaliser("  Pharmacie  Mame-Diarra É. ") == "pharmacie mame diarra e"


def reference(*lignes) -> pd.DataFrame:
    base = {
        "id_osm": "node/1",
        "nom": "Pharmacie Mame Diarra",
        "type": "pharmacie",
        "pays": "SN",
        "ville": "Dakar",
        "adresse": None,
        "latitude": 14.69,
        "longitude": -17.44,
    }
    return pd.DataFrame([base | ligne for ligne in lignes] or [base])


def a_completer(*lignes) -> pd.DataFrame:
    base = dict.fromkeys(["nom", "type", "pays", "ville"])
    df = pd.DataFrame([base | ligne for ligne in lignes])
    df.index = df.index + 2
    return df


def test_meme_nom_accepte():
    resultat = rapprocher(a_completer({"nom": "PHARMACIE MAME-DIARRA"}), reference())
    ligne = resultat.loc[2]
    assert (ligne["statut"], ligne["score"], ligne["ref"]) == ("accepte", 100, "osm:node/1")
    assert (ligne["latitude"], ligne["ville"]) == (14.69, "Dakar")


def test_nom_eloigne_sans_correspondance():
    ligne = rapprocher(a_completer({"nom": "Clinique Les Mamelles"}), reference()).loc[2]
    assert ligne["statut"] == "aucun"
    assert pd.isna(ligne["ref"]) and pd.isna(ligne["latitude"])


def test_nom_proche_a_verifier():
    ligne = rapprocher(a_completer({"nom": "Pharmacie Mame Diara Fall"}), reference()).loc[2]
    assert ligne["statut"] == "a_verifier"
    assert 75 <= ligne["score"] < 90


def test_homonymes_sans_ville_a_verifier():
    ref = reference({}, {"id_osm": "node/2", "ville": "Thiès", "latitude": 14.79})
    ligne = rapprocher(a_completer({"nom": "Pharmacie Mame Diarra"}), ref).loc[2]
    assert ligne["statut"] == "a_verifier"


def test_homonymes_departages_par_la_ville():
    ref = reference({}, {"id_osm": "node/2", "ville": "Thiès", "latitude": 14.79})
    ligne = rapprocher(a_completer({"nom": "Pharmacie Mame Diarra", "ville": "thies"}), ref).loc[2]
    assert (ligne["statut"], ligne["ref"]) == ("accepte", "osm:node/2")


def test_pays_connu_filtre_les_candidats():
    ligne = rapprocher(a_completer({"nom": "Pharmacie Mame Diarra", "pays": "CI"}), reference())
    assert ligne.loc[2, "statut"] == "aucun"


def test_type_connu_filtre_les_candidats():
    ligne = rapprocher(
        a_completer({"nom": "Pharmacie Mame Diarra", "type": "clinique"}), reference()
    )
    assert ligne.loc[2, "statut"] == "aucun"


def test_index_conserve():
    resultat = rapprocher(a_completer({"nom": "A"}, {"nom": "Pharmacie Mame Diarra"}), reference())
    assert resultat.index.tolist() == [2, 3]


def test_localite_en_table():
    element = {"type": "node", "id": 1, "lat": 14.7, "lon": -17.4}
    element["tags"] = {"name": "Dakar", "place": "city"}
    assert vers_localites([element], "SN").to_dict("records") == [
        {"nom": "Dakar", "place": "city", "pays": "SN", "latitude": 14.7, "longitude": -17.4}
    ]


@pytest.mark.parametrize(
    ("scores", "attendu"),
    [
        ([], "aucun"),
        ([74], "aucun"),
        ([80], "a_verifier"),
        ([95, 92], "a_verifier"),
        ([95, 89], "accepte"),
        ([90], "accepte"),
    ],
)
def test_classer(scores, attendu):
    assert classer(scores) == attendu
