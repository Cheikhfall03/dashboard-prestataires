import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from prestataires.geo import (
    centres_villes,
    completer_admin,
    haversine_km,
    regions,
    villes_les_plus_proches,
)

DEGRE_KM = 111.19


def test_haversine_un_degre_de_latitude():
    assert haversine_km(0, 0, 1, 0) == pytest.approx(DEGRE_KM, abs=0.1)


def test_haversine_vectorise():
    distances = haversine_km(0, 0, np.array([0.0, 1.0]), np.array([0.0, 0.0]))
    assert distances == pytest.approx([0, DEGRE_KM], abs=0.1)


def localites(*lignes) -> pd.DataFrame:
    return pd.DataFrame(lignes, columns=["nom", "place", "latitude", "longitude"])


def proche(latitude, longitude, *lignes):
    return villes_les_plus_proches(
        pd.Series([latitude]), pd.Series([longitude]), localites(*lignes)
    ).iloc[0]


def test_ville_preferee_au_village_plus_proche():
    # Ville à environ 11 km, village à environ 1 km.
    assert proche(0, 0, ("Ville", "city", 0.1, 0), ("Village", "village", 0.01, 0)) == "Ville"


def test_village_si_aucune_ville_a_moins_de_20_km():
    assert proche(0, 0, ("Ville", "town", 0.3, 0), ("Village", "village", 0.02, 0)) == "Village"


def test_rien_a_proximite():
    assert pd.isna(proche(0, 0, ("Ville", "city", 0.3, 0), ("Village", "village", 0.1, 0)))


def test_sans_coordonnees_pas_de_ville():
    assert pd.isna(proche(np.nan, np.nan, ("Ville", "city", 0, 0)))


def limites() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"pays": ["SN", "CI"], "region": ["Alpha", "Beta"]},
        geometry=[box(0, 0, 1, 1), box(2, 2, 3, 3)],
        crs="EPSG:4326",
    )


def test_region_par_inclusion():
    resultat = regions(pd.Series([0.5, 2.5, 5.0]), pd.Series([0.5, 2.5, 5.0]), limites())
    assert resultat["region"].tolist()[:2] == ["Alpha", "Beta"]
    assert resultat["pays"].tolist()[:2] == ["SN", "CI"]
    assert pd.isna(resultat["region"].iloc[2])


def test_region_conserve_l_index():
    resultat = regions(pd.Series([0.5], index=[7]), pd.Series([0.5], index=[7]), limites())
    assert resultat.index.tolist() == [7]


def test_completer_ne_remplit_que_les_champs_vides():
    df = pd.DataFrame(
        {
            "pays": [None, "SN", None],
            "region": [None, "Gardée", None],
            "ville": [None, None, None],
            "latitude": [0.5, 0.5, np.nan],
            "longitude": [0.5, 0.5, np.nan],
        },
        index=[2, 3, 4],
    )
    resultat = completer_admin(df, limites(), localites(("Ville", "city", 0.5, 0.5)))
    assert resultat.loc[2, ["pays", "region", "ville"]].tolist() == ["SN", "Alpha", "Ville"]
    assert resultat.loc[3, "region"] == "Gardée"
    assert resultat.loc[4, ["pays", "region", "ville"]].isna().all()


def centres(*lignes, villes=("Thiès",), pays=(None,)):
    localites = pd.DataFrame(lignes, columns=["nom", "place", "pays", "latitude", "longitude"])
    return centres_villes(pd.Series(villes), pd.Series(pays), localites)


def test_centre_par_nom_sans_accent_ni_casse():
    resultat = centres(("THIES", "city", "SN", 14.79, -16.93))
    assert resultat.iloc[0].tolist() == [14.79, -16.93]


def test_centre_dans_le_pays_connu():
    resultat = centres(
        ("Thiès", "city", "SN", 14.79, -16.93), ("Thiès", "town", "CI", 6.0, -5.0), pays=("CI",)
    )
    assert resultat.iloc[0].tolist() == [6.0, -5.0]


def test_ville_preferee_au_village_homonyme():
    resultat = centres(("Thiès", "village", "SN", 1.0, 1.0), ("Thiès", "city", "SN", 14.79, -16.93))
    assert resultat.iloc[0].tolist() == [14.79, -16.93]


def test_homonymes_ambigus_pas_de_centre():
    resultat = centres(("Thiès", "town", "SN", 14.79, -16.93), ("Thiès", "town", "SN", 13.0, -15.0))
    assert resultat.iloc[0].isna().all()


def test_ville_inconnue_pas_de_centre():
    assert centres(("Dakar", "city", "SN", 14.7, -17.4)).iloc[0].isna().all()


def test_doublons_proches_d_une_meme_ville_fusionnes():
    resultat = centres(
        ("Thiès", "city", "SN", 14.79, -16.93), ("Thiès", "city", "SN", 14.80, -16.93)
    )
    assert resultat.iloc[0].tolist() == pytest.approx([14.795, -16.93])
