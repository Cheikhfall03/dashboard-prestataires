import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from prestataires.couverture import bornes_quintiles, couverture, population_par_zone, regions


def departements() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "pays": ["SN", "SN", "SN"],
            "code": ["SN01", "SN02", "SN03"],
            "departement": ["Alpha", "Beta", "Gamma"],
            "region": ["Nord", "Nord", "Sud"],
            "population": [200_000.0, 50_000.0, 300_000.0],
        },
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1), box(2, 0, 3, 1)],
        crs="EPSG:4326",
    )


def points(*lignes) -> pd.DataFrame:
    return pd.DataFrame(lignes, columns=["type", "latitude", "longitude"])


def test_indicateurs_par_departement():
    resultat = couverture(
        points(("pharmacie", 0.5, 0.5), ("hopital", 0.5, 0.6), ("pharmacie", 0.5, 1.5)),
        departements(),
    ).set_index("code")
    assert resultat["prestataires"].to_dict() == {"SN01": 2, "SN02": 1, "SN03": 0}
    assert resultat.loc["SN01", "habitants_par_prestataire"] == 100_000
    assert resultat.loc["SN02", "pour_100k"] == 2.0
    assert np.isnan(resultat.loc["SN03", "habitants_par_prestataire"])
    assert resultat.loc["SN03", "pour_100k"] == 0


def test_lignes_des_prestataires_par_departement():
    resultat = couverture(
        points(("pharmacie", 0.5, 0.5), ("hopital", 0.5, 1.5), ("pharmacie", 0.5, 0.6)),
        departements(),
    ).set_index("code")
    assert resultat["lignes"].to_dict() == {"SN01": [0, 2], "SN02": [1], "SN03": []}


def test_classement_a_prospecter():
    resultat = couverture(
        points(("pharmacie", 0.5, 0.5), ("hopital", 0.5, 0.6), ("pharmacie", 0.5, 1.5)),
        departements(),
    )
    assert resultat.sort_values("rang")["code"].tolist() == ["SN03", "SN01", "SN02"]


def test_sans_prestataire_classes_par_population():
    resultat = couverture(points(), departements())
    assert resultat.sort_values("rang")["code"].tolist() == ["SN03", "SN01", "SN02"]


def test_filtre_par_type():
    resultat = couverture(
        points(("pharmacie", 0.5, 0.5), ("hopital", 0.5, 0.6)), departements(), type="hopital"
    ).set_index("code")
    assert resultat.loc["SN01", "prestataires"] == 1


def test_points_sans_coordonnees_ou_hors_zone_ignores():
    resultat = couverture(
        points(("pharmacie", None, None), ("pharmacie", 9.0, 9.0)), departements()
    )
    assert resultat["prestataires"].sum() == 0


def test_regions_reunissent_leurs_departements():
    resultat = regions(departements().assign(district=None, niveau="departement")).set_index(
        "departement"
    )
    assert resultat["population"].to_dict() == {"Nord": 250_000.0, "Sud": 300_000.0}
    assert resultat.loc["Nord", "geometry"].equals(box(0, 0, 2, 1))
    assert set(resultat["niveau"]) == {"region"}
    assert resultat["code"].is_unique


def test_couverture_par_region():
    resultat = couverture(
        points(("pharmacie", 0.5, 0.5), ("hopital", 0.5, 1.5)),
        regions(departements().assign(district=None, niveau="departement")),
    ).set_index("departement")
    assert resultat.loc["Nord", "prestataires"] == 2
    assert resultat.loc["Nord", "habitants_par_prestataire"] == 125_000


def test_bornes_quintiles_arrondies():
    valeurs = pd.Series([10_123.0, 20_456.0, 30_789.0, 40_000.0, 50_000.0, 61_234.0, np.nan])
    assert bornes_quintiles(valeurs) == [20_000, 31_000, 40_000, 50_000]


def test_bornes_quintiles_sans_doublon():
    assert bornes_quintiles(pd.Series([5_000.0, 5_000.0, 5_000.0, 80_000.0])) == [5_000, 35_000]
    assert bornes_quintiles(pd.Series([np.nan])) == []


@pytest.fixture
def raster(tmp_path):
    chemin = tmp_path / "population.tif"
    valeurs = np.array([[1, 2, 3, 4], [5, 6, 7, -99]], dtype="float32")
    with rasterio.open(
        chemin,
        "w",
        driver="GTiff",
        height=2,
        width=4,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(0, 1, 0.5, 0.5),
        nodata=-99,
    ) as sortie:
        sortie.write(valeurs, 1)
    return chemin


def test_population_additionnee_par_zone_sans_les_vides(raster):
    zones = gpd.GeoDataFrame(
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)], index=["a", "b"], crs="EPSG:4326"
    )
    assert population_par_zone(zones, raster).to_dict() == {"a": 14.0, "b": 14.0}
