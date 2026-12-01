"""Districts et noms officiels de la Côte d'Ivoire, communes d'Abidjan (ADR-0026)."""

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString
from shapely.ops import polygonize, unary_union

from prestataires.osm import telecharger

# Région OCHA : (nom officiel, district).
REGIONS_CI = {
    "Agneby-Tiassa": ("Agnéby-Tiassa", "Lagunes"),
    "Bafing": ("Bafing", "Woroba"),
    "Bagoue": ("Bagoué", "Savanes"),
    "Belier": ("Bélier", "Lacs"),
    "Bere": ("Béré", "Woroba"),
    "Bounkani": ("Bounkani", "Zanzan"),
    "Cavally": ("Cavally", "Montagnes"),
    "District Autonome D'Abidjan": ("District autonome d'Abidjan", "Abidjan"),
    "District Autonome De Yamoussoukro": ("District autonome de Yamoussoukro", "Yamoussoukro"),
    "Folon": ("Folon", "Denguélé"),
    "Gbeke": ("Gbêkê", "Vallée du Bandama"),
    "Gbokle": ("Gbôklé", "Bas-Sassandra"),
    "Goh": ("Gôh", "Gôh-Djiboua"),
    "Gontougo": ("Gontougo", "Zanzan"),
    "Grands Ponts": ("Grands-Ponts", "Lagunes"),
    "Guemon": ("Guémon", "Montagnes"),
    "Hambol": ("Hambol", "Vallée du Bandama"),
    "Haut-Sassandra": ("Haut-Sassandra", "Sassandra-Marahoué"),
    "Iffou": ("Iffou", "Lacs"),
    "Indenie-Djuablin": ("Indénié-Djuablin", "Comoé"),
    "Kabadougou": ("Kabadougou", "Denguélé"),
    "Loh-Djiboua": ("Lôh-Djiboua", "Gôh-Djiboua"),
    "Marahoue": ("Marahoué", "Sassandra-Marahoué"),
    "Me": ("La Mé", "Lagunes"),
    "Moronou": ("Moronou", "Lacs"),
    "N'Zi": ("N'Zi", "Lacs"),
    "Nawa": ("Nawa", "Bas-Sassandra"),
    "Poro": ("Poro", "Savanes"),
    "San Pedro": ("San-Pédro", "Bas-Sassandra"),
    "Sud-Comoe": ("Sud-Comoé", "Comoé"),
    "Tchologo": ("Tchologo", "Savanes"),
    "Tonkpi": ("Tonkpi", "Montagnes"),
    "Worodougou": ("Worodougou", "Woroba"),
}
ABIDJAN = "Abidjan"
REQUETE_COMMUNES = """[out:json][timeout:200];
rel["boundary"="administrative"]["admin_level"="8"](5.2,-4.2,5.5,-3.8);
out geom;"""


def nommer(zones: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Noms officiels des régions ivoiriennes et district ; KeyError pour une région inconnue."""
    zones = zones.copy()
    ci = zones["pays"] == "CI"
    officiels = [REGIONS_CI[region] for region in zones.loc[ci, "region"]]
    zones["district"] = None
    zones.loc[ci, "district"] = [district for _, district in officiels]
    zones.loc[ci, "region"] = [nom for nom, _ in officiels]
    zones["niveau"] = "departement"
    return zones


def _combler(geometries: list, enveloppe) -> list:
    """Rattache chaque morceau de l'enveloppe non couvert à la commune de plus longue frontière."""
    geometries = list(geometries)
    reste = shapely.difference(enveloppe, shapely.union_all(geometries))
    for morceau in shapely.get_parts(reste):
        contact = shapely.length(shapely.intersection(shapely.boundary(geometries), morceau))
        cible = (
            int(np.argmax(contact))
            if contact.max() > 0
            else int(np.argmin(shapely.distance(geometries, morceau)))
        )
        geometries[cible] = shapely.union(geometries[cible], morceau)
    return geometries


def decouper_abidjan(
    zones: gpd.GeoDataFrame, sous_prefectures: gpd.GeoDataFrame, communes: gpd.GeoDataFrame
) -> gpd.GeoDataFrame:
    """Remplace le département d'Abidjan par ses communes et ses autres sous-préfectures."""
    est_abidjan = (zones["pays"] == "CI") & (zones["departement"] == ABIDJAN)
    abidjan = zones[est_abidjan].iloc[0]
    du_departement = sous_prefectures[sous_prefectures["departement"] == ABIDJAN]
    centre = du_departement.loc[du_departement["nom"] == ABIDJAN, "geometry"].iloc[0]
    retenues = communes[communes.representative_point().within(centre)]
    decoupees = _combler(retenues.intersection(centre).to_numpy(), centre)
    nouvelles = pd.concat(
        [
            retenues.assign(geometry=decoupees, niveau="commune"),
            du_departement[du_departement["nom"] != ABIDJAN].assign(niveau="sous_prefecture"),
        ],
        ignore_index=True,
    )
    nouvelles = (
        nouvelles.drop(columns="departement")
        .rename(columns={"nom": "departement"})[["code", "departement", "niveau", "geometry"]]
        .assign(pays="CI", district=abidjan["district"], region=abidjan["region"])
    )
    return gpd.GeoDataFrame(
        pd.concat([zones[~est_abidjan], nouvelles], ignore_index=True), crs=zones.crs
    )


def _polygone(relation: dict):
    contours = [
        LineString([(p["lon"], p["lat"]) for p in membre["geometry"]])
        for membre in relation["members"]
        if membre["type"] == "way" and membre.get("role") == "outer"
    ]
    return unary_union(list(polygonize(unary_union(contours))))


def telecharger_communes() -> gpd.GeoDataFrame:
    relations = telecharger(REQUETE_COMMUNES, "CI")
    return gpd.GeoDataFrame(
        {
            "code": [f"osm:relation/{r['id']}" for r in relations],
            "nom": [r["tags"]["name"] for r in relations],
        },
        geometry=[_polygone(r) for r in relations],
        crs="EPSG:4326",
    )
