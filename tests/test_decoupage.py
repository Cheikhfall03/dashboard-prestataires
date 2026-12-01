import geopandas as gpd
import pytest
from shapely.geometry import box

from prestataires.decoupage import REGIONS_CI, decouper_abidjan, nommer


def zones(*lignes) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        [
            dict(zip(["code", "departement", "region", "pays"], ligne[:4], strict=True))
            for ligne in lignes
        ],
        geometry=[ligne[4] for ligne in lignes],
        crs="EPSG:4326",
    )


def test_trente_et_une_regions_et_deux_districts_autonomes():
    districts = {district for _, district in REGIONS_CI.values()}
    assert len(REGIONS_CI) == 33
    assert len(districts) == 14


def test_noms_officiels_et_district():
    z = nommer(
        zones(
            ("CI1", "Dabou", "Grands Ponts", "CI", box(0, 0, 1, 1)),
            ("CI2", "Abidjan", "District Autonome D'Abidjan", "CI", box(1, 0, 2, 1)),
            ("SN1", "Thiès", "Thiès", "SN", box(2, 0, 3, 1)),
        )
    )
    assert z["region"].tolist() == ["Grands-Ponts", "District autonome d'Abidjan", "Thiès"]
    assert z["district"].tolist()[:2] == ["Lagunes", "Abidjan"]
    assert z["district"].isna().tolist() == [False, False, True]
    assert z["niveau"].unique().tolist() == ["departement"]


def test_region_inconnue_refusee():
    with pytest.raises(KeyError):
        nommer(zones(("CI1", "X", "Nouvelle région", "CI", box(0, 0, 1, 1))))


def test_abidjan_remplace_par_communes_et_sous_prefectures():
    departements = nommer(
        zones(
            ("CI1", "Abidjan", "District Autonome D'Abidjan", "CI", box(0, 0, 4, 2)),
            ("CI2", "Dabou", "Grands Ponts", "CI", box(4, 0, 5, 2)),
        )
    )
    sous_prefectures = gpd.GeoDataFrame(
        {"code": ["SP1", "SP2"], "nom": ["Abidjan", "Anyama"], "departement": ["Abidjan"] * 2},
        geometry=[box(0, 0, 2, 2), box(2, 0, 4, 2)],
        crs="EPSG:4326",
    )
    communes = gpd.GeoDataFrame(
        {"code": ["osm:1", "osm:2", "osm:3"], "nom": ["Cocody", "Yopougon", "Hors Abidjan"]},
        geometry=[box(0, 0, 1, 2.5), box(1, 0, 2, 2), box(2.5, 0, 3, 1)],
        crs="EPSG:4326",
    )
    z = decouper_abidjan(departements, sous_prefectures, communes).set_index("departement")
    assert sorted(z.index) == ["Anyama", "Cocody", "Dabou", "Yopougon"]
    assert z.loc["Cocody", "geometry"].bounds == (0, 0, 1, 2)
    assert z.loc[["Cocody", "Anyama"], "niveau"].tolist() == ["commune", "sous_prefecture"]
    assert z.loc["Cocody", ["district", "region"]].tolist() == [
        "Abidjan",
        "District autonome d'Abidjan",
    ]


def test_espace_entre_communes_rattache_a_la_commune_voisine():
    departements = nommer(
        zones(("CI1", "Abidjan", "District Autonome D'Abidjan", "CI", box(0, 0, 2, 2)))
    )
    sous_prefectures = gpd.GeoDataFrame(
        {"code": ["SP1"], "nom": ["Abidjan"], "departement": ["Abidjan"]},
        geometry=[box(0, 0, 2, 2)],
        crs="EPSG:4326",
    )
    communes = gpd.GeoDataFrame(
        {"code": ["osm:1", "osm:2"], "nom": ["Cocody", "Yopougon"]},
        geometry=[box(0, 0, 1, 2), box(1, 0, 1.8, 2)],
        crs="EPSG:4326",
    )
    z = decouper_abidjan(departements, sous_prefectures, communes).set_index("departement")
    assert z.loc["Yopougon", "geometry"].bounds == (1, 0, 2, 2)
    assert z.loc["Cocody", "geometry"].bounds == (0, 0, 1, 2)
